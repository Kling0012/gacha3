"""#703: 天井の決まりが消したレアリティ・景品を指したままのイベントを書き出しても、そのファイルを取り込める。

ファイルに無いレアリティ・景品の id は取り込みで落とす（元のイベントでも引く時に使われない）。
落とすと何も指さなくなる決まりは、空にすると「どの景品でも」に変わってしまうので、消した物を指したまま残す
（元のイベントと同じく、その決まりは何も渡さない）。
"""
from sqlalchemy import select

from app.models.gacha import GachaPrize, GachaSet
from app.models.prize_tag import PrizeTag
from tests.test_p0_integration import _setup
from tests.test_void_choice_delivery_573 import no_rate_limit  # noqa: F401


async def _import(client, h, doc):
    r = await client.post("/api/projects/import", json={"document": doc}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    return new, (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]["id"]


async def _rules(db_session, sid):
    db_session.expire_all()
    return (await db_session.get(GachaSet, sid)).pity_rules


async def test_import_after_deleting_rule_tag(client, db_session, test_user_token, test_project):
    pid = test_project.id
    base, h, ids = await _setup(client, test_user_token, pid)
    sid = int(base.rsplit("/", 1)[1])
    ur = (await client.post(f"/api/projects/{pid}/tags", json={"name": "UR", "sort_order": 4, "gacha_set_id": sid}, headers=h)).json()
    rules = [{"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "tag_ids": [ids["ssr"]["id"], ur["id"]]}]
    assert (await client.patch(base, json={"pity_enabled": True, "pity_rules": rules}, headers=h)).status_code == 200
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()["id"]
    assert (await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 200
    # 景品の無い UR は引いた後でも消せる（天井の決まりには消した UR の id が残る）
    assert (await client.delete(f"/api/projects/{pid}/tags/{ur['id']}", headers=h)).status_code == 204
    doc = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    new, nsid = await _import(client, h, doc)
    tags = {t.id: t.name for t in (await db_session.scalars(select(PrizeTag).where(PrizeTag.gacha_set_id == nsid))).all()}
    assert [tags.get(x) for x in (await _rules(db_session, nsid))[0]["tag_ids"]] == ["SSR"]


async def test_import_drops_deleted_prize_from_rule(client, db_session, test_user_token, test_project):
    pid = test_project.id
    base, h, ids = await _setup(client, test_user_token, pid, rules=lambda rare, **k: [
        {"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "prize_ids": [rare["id"]]}])
    doc = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    doc["gachas"][0]["pity_rules"][0]["prize_ids"].append("999999")  # 消した景品
    _, nsid = await _import(client, h, doc)
    rare = await db_session.scalar(select(GachaPrize.id).where(GachaPrize.gacha_set_id == nsid, GachaPrize.name == "レア"))
    assert (await _rules(db_session, nsid))[0]["prize_ids"] == [rare]


async def test_rule_pointing_only_at_deleted_tag_still_gives_nothing(client, db_session, test_user_token, test_project, test_target):
    """元のイベントでは消したレアリティだけを指す「1 連ごと」は何も渡さない。取り込んだ先でも同じ（空にして「どれでも」にしない）。"""
    pid = test_project.id
    base, h, ids = await _setup(client, test_user_token, pid, rules=lambda **k: [
        {"type": "every_n", "index": 0, "every_n": 1, "quantity": 1, "tag_ids": [999999]}])
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert r.status_code == 200 and r.json()["total_rolls"] == 1, r.text
    doc = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    new, nsid = await _import(client, h, doc)
    assert (await _rules(db_session, nsid))[0]["tag_ids"] == [999999]
    nt = (await client.post(f"/api/projects/{new}/targets", json={"name": "ゆき"}, headers=h)).json()["id"]
    r = await client.post(f"/api/projects/{new}/gacha-sets/{nsid}/roll?detail=rolls", json={"target_id": nt, "count": 1}, headers=h)
    assert r.status_code == 200 and r.json()["total_rolls"] == 1, r.text


async def test_rule_pointing_at_prize_of_another_gacha_is_rejected(client, test_user_token, test_project):
    pid = test_project.id
    base, h, ids = await _setup(client, test_user_token, pid, rules=lambda rare, **k: [
        {"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "prize_ids": [rare["id"]]}])
    doc = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    other = dict(doc["gachas"][0], id="other", pity_rules=[], prizes=[dict(doc["gachas"][0]["prizes"][0], id="p-other")])
    doc["gachas"].append(other)
    doc["gachas"][0]["pity_rules"][0]["prize_ids"] = ["p-other"]
    r = await client.post("/api/projects/import", json={"document": doc}, headers=h)
    assert r.status_code == 422, r.text
