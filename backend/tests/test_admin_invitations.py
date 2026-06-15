"""
Admin invitation API tests — URL-only invitation support.

Exercises the admin router (Basic-auth app on admin_main) over HTTP:
creating invitations without an email, registering through such tokens
with site_role inheritance, and the invitation list exposing the creator email.
"""


async def test_admin_creates_invitation_without_email(admin_client, super_admin_user):
    """URL-only 招待を email なしで作成できる"""
    resp = await admin_client.post("/admin/invitations", json={
        "site_role": "normal",
        "expires_in_days": 7,
    })
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["invite_email"] is None
    assert body["token"]
    assert body["invite_url"].endswith(body["token"])


async def test_admin_invitation_url_only_registers_with_site_role(admin_client, client, super_admin_user):
    """URL-only の super_admin 招待で登録すると site_role が継承される"""
    create = await admin_client.post("/admin/invitations", json={
        "site_role": "super_admin",
        "expires_in_days": 7,
    })
    assert create.status_code == 201, create.text
    token = create.json()["token"]
    assert create.json()["invite_email"] is None

    reg = await client.post("/api/auth/invite/register", json={
        "token": token,
        "email": "invited-admin@example.com",
        "password": "password123",
    })
    assert reg.status_code == 201, reg.text
    user = reg.json()["user"]
    assert user["email"] == "invited-admin@example.com"
    assert user["site_role"] == "super_admin"


async def test_admin_invitation_list_returns_created_by_email(admin_client, super_admin_user):
    """招待一覧に created_by_email が含まれる（作成者追跡）"""
    create = await admin_client.post("/admin/invitations", json={
        "site_role": "normal",
        "expires_in_days": 7,
    })
    assert create.status_code == 201, create.text

    resp = await admin_client.get("/admin/invitations")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) >= 1
    latest = body[0]  # ordered by created_at desc
    assert "created_by_email" in latest
    assert latest["created_by_email"] == super_admin_user.email
