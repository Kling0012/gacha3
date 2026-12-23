"""イベントの書き出し・取り込み（利用者 2026-11-22 16:03）: ひな形が既定、参加者・記録は選んだときだけ、
景品は同じ配信者の景品ライブラリを指すだけ、同じ名前の人は共通の名簿の人。"""
import json
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.models.listener import Listener
from app.models.prize_tag import PrizeTag


@pytest.fixture(autouse=True)
def _clean_rate_limit_store():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


def H(tok):
    return {"Authorization": f"Bearer {tok}"}

from tests.test_p0_integration import _setup  # noqa: E402
from app.models.gacha import GachaRoll  # noqa: E402


def _rules(n, ssr, common, rare):
    return [{"index": 0, "type": "per_draw", "draw_count": 11, "minimum_count": 1, "tag_ids": [ssr["id"]]}]


async def _project_with_rolls(client, token):
    h = H(token)
    pid = (await client.post("/api/projects", json={"name": "冬の企画", "description": "説明"}, headers=h)).json()["id"]
    base, h, ids = await _setup(client, token, pid, rules=_rules)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    r = await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 11}, headers=h)
    assert r.status_code == 200, r.text
    return pid, base, h, ids, t


async def test_export_template_then_import_recreates_it(client, test_user_token, db_session):
    pid, base, h, ids, t = await _project_with_rolls(client, test_user_token)
    doc = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    assert doc["format"] == "gacha3-project" and "participants" not in doc and "records" not in doc
    r = await client.post("/api/projects/import", json={"document": doc}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    assert r.json()["participants"] == 0 and r.json()["rolls"] == 0
    old_s = (await client.get(f"/api/projects/{pid}/gacha-sets", headers=h)).json()["items"][0]
    new_s = (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]
    for k in ("name", "draw_mode", "probability_mode", "pt_per_roll", "bundles", "pity_enabled", "status"):
        assert new_s[k] == old_s[k], k
    # 景品は同じ景品ライブラリのファイル、レアリティは新しいイベントの物
    assert sorted(p["file_id"] for p in new_s["prizes"]) == sorted(p["file_id"] for p in old_s["prizes"])
    new_tags = {x["id"]: x["name"] for x in (await client.get(f"/api/projects/{new}/tags", headers=h)).json()["items"]}
    assert sorted(new_tags.values()) == ["N", "SSR"]
    assert [new_tags[i] for i in new_s["pity_rules"][0]["tag_ids"]] == ["SSR"]
    assert (await client.get(f"/api/projects/{new}/targets", headers=h)).json()["items"] == []


async def test_import_with_records_uses_shared_listener(client, test_user_token, db_session):
    pid, base, h, ids, t = await _project_with_rolls(client, test_user_token)
    doc = (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()
    assert [p["name"] for p in doc["participants"]] == ["ゆき"] and len(doc["records"]["rolls"]) == 11
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    nt = (await client.get(f"/api/projects/{new}/targets", headers=h)).json()["items"]
    assert len(nt) == 1 and nt[0]["listener_id"] == t["listener_id"] and nt[0]["dl_token"] != t["dl_token"]
    assert len((await db_session.scalars(select(Listener).where(Listener.name == "ゆき"))).all()) == 1
    from app.services import roll_store
    rows = await roll_store.rolls_for(db_session, target_id=nt[0]["id"])
    assert len(rows) == 11 and sum(x.pt_spent for x in rows) == 1000
    # 受け取りページにも同じ景品が出る
    page = (await client.get(f"/api/download/{nt[0]['dl_token']}/info")).status_code
    assert page == 200


async def test_import_rejects_files_outside_library(client, test_user_token, test_other_user_token):
    pid, base, h, ids, t = await _project_with_rolls(client, test_user_token)
    doc = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    r = await client.post("/api/projects/import", json={"document": doc}, headers=H(test_other_user_token))
    assert r.status_code == 422 and "景品ライブラリ" in r.json()["detail"]
    assert (await client.post("/api/projects/import", json={"document": {"format": "x"}}, headers=h)).status_code == 422
    assert (await client.post("/api/projects/import", json={"document": doc, "include_records": True}, headers=h)).status_code == 422


def _minimal_doc(**overrides):
    doc = {
        "format": "gacha3-project",
        "version": 1,
        "project": {"name": "テスト企画"},
        "tags": [],
        "gachas": [],
    }
    doc.update(overrides)
    return doc


async def test_import_rejects_proof_payload(client, test_user_token):
    h = H(test_user_token)
    tags = [{"id": f"t{i}", "name": f"Tag-{i}", "color": "#9CA3AF", "sort_order": i} for i in range(600)]
    gachas = [
        {
            "id": f"g{i}",
            "name": f"Gacha-{i}",
            "draw_mode": "infinite",
            "probability_mode": "weight",
            "prizes": [{"id": f"p{i}", "name": f"Prize-{i}", "weight": 1, "tag_id": "t0"}],
        }
        for i in range(10)
    ]
    draws = [{"id": f"d{i}", "gacha_id": "g0", "participant_id": "u0", "kind": "normal"} for i in range(1500)]
    rolls = [
        {
            "gacha_id": "g0",
            "participant_id": "u0",
            "prize_id": "p0",
            "roll_number": i + 1,
            "is_pity": False,
            "is_free_draw": False,
            "is_comp": False,
            "pt_spent": 0,
            "draw_id": f"d{i}",
        }
        for i in range(1500)
    ]
    pity_grants = [
        {"gacha_id": "g0", "participant_id": "u0", "prize_id": "p0", "status": "pending", "draw_id": f"d{i}"}
        for i in range(1500)
    ]
    doc = _minimal_doc(
        tags=tags,
        gachas=gachas,
        participants=[{"id": "u0", "name": "リスナー0", "is_archived": False, "common_files": []}],
        records={"draws": draws, "rolls": rolls, "pity_grants": pity_grants},
    )
    r = await client.post(
        "/api/projects/import",
        json={"document": doc, "include_participants": True, "include_records": True},
        headers=h,
    )
    assert r.status_code in (413, 422), r.text


async def test_import_rejects_oversized_tags(client, test_user_token, monkeypatch):
    h = H(test_user_token)
    monkeypatch.setattr(settings, "IMPORT_MAX_TAGS", 5)
    tags = [{"id": f"t{i}", "name": f"Tag-{i}", "gacha_id": "g0"} for i in range(6)]
    doc = _minimal_doc(tags=tags, gachas=[{"id": "g0", "name": "G0", "prizes": []}])
    r = await client.post("/api/projects/import", json={"document": doc}, headers=h)
    assert r.status_code == 422, r.text


async def test_import_rejects_legacy_tag_amplification(client, test_user_token, monkeypatch):
    h = H(test_user_token)
    monkeypatch.setattr(settings, "IMPORT_MAX_TAGS", 500)
    monkeypatch.setattr(settings, "IMPORT_MAX_TOTAL_CLONED_TAGS", 20)
    # 5 legacy tags (no gacha_id) * 5 gachas = 25 > 20
    tags = [{"id": f"t{i}", "name": f"Tag-{i}", "color": "#9CA3AF", "sort_order": i} for i in range(5)]
    gachas = [{"id": f"g{i}", "name": f"Gacha-{i}", "prizes": []} for i in range(5)]
    doc = _minimal_doc(tags=tags, gachas=gachas)
    r = await client.post("/api/projects/import", json={"document": doc}, headers=h)
    assert r.status_code == 422, r.text


@pytest.mark.parametrize(
    ("record_key", "setting_name"),
    [
        ("draws", "IMPORT_MAX_DRAWS"),
        ("rolls", "IMPORT_MAX_ROLLS"),
        ("pity_grants", "IMPORT_MAX_PITY_GRANTS"),
        ("deferred_pity_grants", "IMPORT_MAX_DEFERRED_PITY_GRANTS"),
        ("bonus_uses", "IMPORT_MAX_BONUS_USES"),
        ("target_tallies", "IMPORT_MAX_TARGET_TALLIES"),
        ("distributions", "IMPORT_MAX_DISTRIBUTIONS"),
    ],
)
async def test_import_rejects_oversized_records_arrays(client, test_user_token, monkeypatch, record_key, setting_name):
    h = H(test_user_token)
    monkeypatch.setattr(settings, setting_name, 3)
    doc = _minimal_doc(
        gachas=[{"id": "g0", "name": "G0", "prizes": [{"id": "p0", "name": "P0", "weight": 1}]}],
        participants=[{"id": "u0", "name": "ゆき", "is_archived": False, "common_files": []}],
        records={record_key: [{} for _ in range(4)]},
    )
    r = await client.post(
        "/api/projects/import",
        json={"document": doc, "include_participants": True, "include_records": True},
        headers=h,
    )
    assert r.status_code == 422, r.text


async def test_import_rejects_oversized_body_content_length_and_streamed(client, test_user_token, monkeypatch):
    h = H(test_user_token)
    monkeypatch.setattr(settings, "IMPORT_MAX_BODY_BYTES", 512)
    big_doc = _minimal_doc(project={"name": "テスト", "description": "a" * 1024})
    payload = {"document": big_doc}

    # Content-Length path
    r1 = await client.post("/api/projects/import", json=payload, headers=h)
    assert r1.status_code == 413, r1.text

    # Streamed/chunked body without Content-Length header
    raw_bytes = json.dumps(payload).encode("utf-8")

    async def _chunks():
        for i in range(0, len(raw_bytes), 128):
            yield raw_bytes[i : i + 128]

    r2 = await client.post(
        "/api/projects/import",
        content=_chunks(),
        headers={**h, "Content-Type": "application/json"},
    )
    assert r2.status_code == 413, r2.text


async def test_import_rate_limit_per_user(client, test_user_token, test_other_user_token, monkeypatch):
    monkeypatch.setattr(settings, "IMPORT_RATE_LIMIT_PER_MINUTE", 2)
    payload = {"document": _minimal_doc()}
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        r1 = await client.post("/api/projects/import", json=payload, headers=H(test_user_token))
        r2 = await client.post("/api/projects/import", json=payload, headers=H(test_user_token))
        r3 = await client.post("/api/projects/import", json=payload, headers=H(test_user_token))
        assert r1.status_code == 201, r1.text
        assert r2.status_code == 201, r2.text
        assert r3.status_code == 429, r3.text
        assert "Retry-After" in r3.headers

        # Another user has an independent rate-limit bucket
        r_other = await client.post("/api/projects/import", json=payload, headers=H(test_other_user_token))
        assert r_other.status_code == 201, r_other.text


async def test_clone_tags_into_set_deduplicates_names_in_batch(db_session, test_project, test_gacha_set):
    from app.services.prize_tag import clone_tags_into_set

    existing = PrizeTag(project_id=test_project.id, gacha_set_id=test_gacha_set.id, name="N", color="#9CA3AF", sort_order=0)
    db_session.add(existing)
    await db_session.flush()

    tag_map = await clone_tags_into_set(
        db_session,
        test_project.id,
        test_gacha_set.id,
        [
            {"key": "k_existing", "name": "N", "color": "#000000", "sort_order": 0},
            {"key": "k_ssr_1", "name": "SSR", "color": "#F59E0B", "sort_order": 1},
            {"key": "k_ssr_2", "name": "SSR", "color": "#FFFFFF", "sort_order": 2},
            {"key": "k_ur", "name": "UR", "color": "#EF4444", "sort_order": 3},
        ],
    )
    assert tag_map["k_existing"] == existing.id
    assert tag_map["k_ssr_1"] == tag_map["k_ssr_2"]
    assert tag_map["k_ur"] != tag_map["k_ssr_1"]

    rows = (
        await db_session.scalars(
            select(PrizeTag).where(PrizeTag.gacha_set_id == test_gacha_set.id)
        )
    ).all()
    assert sorted(r.name for r in rows) == ["N", "SSR", "UR"]

