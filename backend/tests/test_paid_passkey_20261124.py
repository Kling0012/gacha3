"""パスキー（2026-11-24 設計案 v13）。試験の中のソフトの認証器（P-256）で、py_webauthn の本物の検証を通す。"""
import base64
import hashlib
import json
import os
import struct

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app.config import settings
from app.models.billing import WebAuthnCredential

RP = "localhost"
ORIGIN = "http://localhost:5173"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def ub64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class SoftKey:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cid = os.urandom(16)
        self.count = 0

    def _cdj(self, typ, challenge):
        return json.dumps({"type": typ, "challenge": challenge, "origin": ORIGIN, "crossOrigin": False}).encode()

    def register(self, opts):
        n = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        auth = hashlib.sha256(opts["rp"]["id"].encode()).digest() + bytes([0x45]) + struct.pack(">I", 0) \
            + b"\0" * 16 + struct.pack(">H", len(self.cid)) + self.cid + cose
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        return {"id": b64u(self.cid), "rawId": b64u(self.cid), "type": "public-key",
                "response": {"clientDataJSON": b64u(self._cdj("webauthn.create", opts["challenge"])), "attestationObject": b64u(att),
                             "transports": ["internal"]}, "clientExtensionResults": {}}

    def assert_(self, opts, rp=RP):
        self.count += 1
        auth = hashlib.sha256(rp.encode()).digest() + bytes([0x05]) + struct.pack(">I", self.count)
        cdj = self._cdj("webauthn.get", opts["challenge"])
        sig = self.key.sign(auth + hashlib.sha256(cdj).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cid), "rawId": b64u(self.cid), "type": "public-key",
                "response": {"clientDataJSON": b64u(cdj), "authenticatorData": b64u(auth), "signature": b64u(sig), "userHandle": None},
                "clientExtensionResults": {}}


@pytest.fixture
def pk_on(monkeypatch):
    monkeypatch.setattr(settings, "WEBAUTHN_RP_ID", RP)
    monkeypatch.setattr(settings, "WEBAUTHN_ORIGINS", ORIGIN)
    monkeypatch.setattr("app.middleware.rate_limit._get_redis", _none)


async def _none():
    return None


def H(t):
    return {"Authorization": f"Bearer {t}"}


async def _register(client, h, key, name=None):
    o = (await client.post("/api/auth/passkey/register/options", headers=h)).json()
    return await client.post("/api/auth/passkey/register/verify", headers=h,
                             json={"state": o["state"], "credential": key.register(o["options"]), "name": name})


async def test_off_404(client, test_user_token):
    assert (await client.post("/api/auth/passkey/register/options", headers=H(test_user_token))).status_code == 404
    assert (await client.post("/api/auth/passkey/login/options")).status_code == 404


async def test_register_login_rename_delete(client, test_user_token, test_user, db_session, pk_on):
    h, key = H(test_user_token), SoftKey()
    r = await _register(client, h, key, "ノート PC")
    assert r.status_code == 200, r.text
    assert r.json()["ask_disable_password"] is True and r.json()["passkeys"][0]["name"] == "ノート PC"
    o = (await client.post("/api/auth/passkey/login/options")).json()
    lr = await client.post("/api/auth/passkey/login/verify", json={"state": o["state"], "credential": key.assert_(o["options"])})
    assert lr.status_code == 200 and lr.json()["user"]["id"] == test_user.id and "access_token" in lr.cookies
    # 同じ state は 2 回使えない
    again = await client.post("/api/auth/passkey/login/verify", json={"state": o["state"], "credential": key.assert_(o["options"])})
    assert again.status_code == 401
    pid = r.json()["passkeys"][0]["id"]
    assert (await client.patch(f"/api/auth/passkeys/{pid}", headers=h, json={"name": "スマホ"})).json()["passkeys"][0]["name"] == "スマホ"
    assert (await client.delete(f"/api/auth/passkeys/{pid}", headers=h)).json()["passkeys"] == []


async def test_wrong_rp_signature_rejected(client, test_user_token, pk_on):
    h, key = H(test_user_token), SoftKey()
    await _register(client, h, key)
    o = (await client.post("/api/auth/passkey/login/options")).json()
    bad = await client.post("/api/auth/passkey/login/verify", json={"state": o["state"], "credential": key.assert_(o["options"], rp="evil.example")})
    assert bad.status_code == 401


async def test_disable_password_blocks_password_login_until_reset(client, test_user_token, test_user, db_session, pk_on):
    h = H(test_user_token)
    assert (await client.delete("/api/auth/password", headers=h)).status_code == 400  # パスキーが無い
    await _register(client, h, SoftKey())
    assert (await client.delete("/api/auth/password", headers=h)).json()["password_disabled"] is True
    r = await client.post("/api/auth/login", json={"email": "test@example.com", "password": "password123"})
    assert r.status_code == 401
    pid = (await client.get("/api/auth/passkeys", headers=h)).json()["passkeys"][0]["id"]
    assert (await client.delete(f"/api/auth/passkeys/{pid}", headers=h)).status_code == 400  # 最後の手段は消せない
    assert (await client.post("/api/auth/password/enable", headers=h)).json()["password_disabled"] is False
    assert (await client.post("/api/auth/login", json={"email": "test@example.com", "password": "password123"})).status_code == 200
