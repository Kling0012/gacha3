"""#273: 回した直後の結果から おまけ・変換・取り消し。履歴の直しと同じ API を、回した応答の draw_id（d<id>）で使う。
おまけは「引きに無かった景品」でも個数を設定して足せること、直した中身が受け取りページ・履歴・記録に出ること。"""
import pytest

from tests.test_draw_edit_a1 import _hist, _prog, _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_bonus_convert_void_from_roll_response(client, db_session, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _setup(client, h, pid)
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 4}, headers=h)).json()
    ref = f"d{r['draw_id']}"
    d = (await client.get(f"/api/projects/{pid}/draws/{ref}", headers=h)).json()
    got = {i["prize_id"]: i["count"] for i in d["items"]}
    # おまけ: 今の個数＋2 に設定する（引きに無い景品でも足せる）
    extra = next(ids[k] for k in ("A", "B", "C") if ids[k] not in got) if len(got) < 3 else ids["A"]
    now = got.get(extra, 0)
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": extra, "count": now + 2}, headers=h)).json()
    assert {i["prize_id"]: i["count"] for i in d["items"]}[extra] == now + 2
    assert d["rolls"] == 6 and d["pt_spent"] == 400  # おまけは値段 0
    assert d["logs"][-1]["action"] == "adjust"
    # 変換: 1 個を別の景品へ
    frm = extra
    to = next(ids[k] for k in ("A", "B", "C") if ids[k] != frm)
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/convert", json={"from_prize_id": frm, "to_prize_id": to, "count": 1}, headers=h)).json()
    assert [g["action"] for g in d["logs"]] == ["adjust", "convert"]
    # 履歴と受け取りページに直した中身
    hist = await _hist(client, h, pid)
    assert hist["total"] == 6
    tok = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"][0]["dl_token"]
    page = (await client.get(f"/api/dl/{tok}")).json()
    names = {e["original_name"] for e in page["text_entries"]}
    want = {k for k in ("A", "B", "C") if any(i["prize_id"] == ids[k] and i["count"] for i in d["items"])}
    assert want <= names
    # 取り消し → 戻す
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/void", headers=h)).json()
    assert d["voided"] is True and (await _prog(client, h, pid, sid, tid))["rolls"] == 0
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/restore", headers=h)).json()
    assert d["voided"] is False and (await _prog(client, h, pid, sid, tid))["rolls"] == 6
