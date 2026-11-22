"""プロジェクトの書き出し・取り込み（利用者 2026-11-22 16:03）: ひな形が既定、参加者・記録は選んだときだけ、
景品は同じ配信者の景品ライブラリを指すだけ、同じ名前の人は共通の名簿の人。"""
from sqlalchemy import select

from app.models.listener import Listener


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
    # 景品は同じ景品ライブラリのファイル、レアリティは新しいプロジェクトの物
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
