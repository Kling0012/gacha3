"""#534: 引き切りで履歴から景品を「替える」とき、替えた先の景品が同じ回の中にもうあれば断る。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha, no_rate_limit  # noqa: F401


async def _roll2(client, h, pid, mode, tid):
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode=mode)
    await _activate(client, h, base)
    r = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 2}, headers=h)).json()
    got = [x["prize_id"] for x in r["results"]]
    assert len(set(got)) == 2, got
    return base, ids, got, f"d{r['draw_id']}"


async def _counts(client, h, pid, ref):
    d = (await client.get(f"/api/projects/{pid}/draws/{ref}", headers=h)).json()
    return {it["prize_id"]: it["count"] for it in d["items"]}


@pytest.mark.parametrize("mode", ["exhaustible_target", "exhaustible_set"])
async def test_convert_to_prize_already_in_same_draw_refused(client, test_user_token, test_project, test_target, mode):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids, (a, b), ref = await _roll2(client, h, pid, mode, tid)
    res = await client.post(f"/api/projects/{pid}/draws/{ref}/convert",
                            json={"from_prize_id": a, "to_prize_id": b, "count": 1}, headers=h)
    assert res.status_code == 409, res.text
    assert "この回" in res.json()["detail"]
    assert await _counts(client, h, pid, ref) == {a: 1, b: 1}
    if mode == "exhaustible_set":
        p = (await client.get(f"{base}/progress", headers=h)).json()
        assert p["remaining"] == 1, p


@pytest.mark.parametrize("mode", ["exhaustible_target", "exhaustible_set"])
async def test_convert_to_prize_not_in_draw_still_works(client, test_user_token, test_project, test_target, mode):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids, (a, b), ref = await _roll2(client, h, pid, mode, tid)
    c = next(x for x in (ids["A"], ids["B"], ids["C"]) if x not in (a, b))
    res = await client.post(f"/api/projects/{pid}/draws/{ref}/convert",
                            json={"from_prize_id": a, "to_prize_id": c, "count": 1}, headers=h)
    assert res.status_code == 200, res.text
    assert await _counts(client, h, pid, ref) == {b: 1, c: 1}


async def test_convert_to_prize_in_same_draw_repeatable_unchanged(client, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1)], draw_mode="repeatable")
    await _activate(client, h, base)
    r = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 4}, headers=h)).json()
    got = [x["prize_id"] for x in r["results"]]
    ref = f"d{r['draw_id']}"
    src = got[0]
    dst = ids["B"] if src == ids["A"] else ids["A"]
    res = await client.post(f"/api/projects/{pid}/draws/{ref}/convert",
                            json={"from_prize_id": src, "to_prize_id": dst, "count": 1}, headers=h)
    assert res.status_code == 200, res.text
    counts = await _counts(client, h, pid, ref)
    assert counts.get(dst, 0) == got.count(dst) + 1
