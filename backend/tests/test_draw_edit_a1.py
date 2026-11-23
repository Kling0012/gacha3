"""履歴から直す（A-1、2026-11-22）: 取り消し・戻す・個数・譲渡・変換・再送信。記録は消さずに印、誰がいつ何をしたかが残る。"""
import pytest
from sqlalchemy import func, select

from app.models.file import File
from app.models.gacha import GachaDraw, GachaDrawLog, GachaRoll


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _setup(client, h, pid, mode="repeatable", stock=None):
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "直す", "draw_mode": mode, "probability_mode": "weight", "pt_per_roll": 100}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for name, w in (("A", 1), ("B", 1), ("C", 1)):
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()
        ids[name] = (await client.post(f"{base}/prizes", json={"name": name, "weight": w, "file_id": f["id"]}, headers=h)).json()["id"]
        ids["f" + name] = f["id"]
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    return s["id"], base, ids


async def _prog(client, h, pid, sid, tid):
    return (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress?target_id={tid}", headers=h)).json()


async def _hist(client, h, pid, **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    return (await client.get(f"/api/projects/{pid}/gacha-history?page_size=200&{qs}", headers=h)).json()


async def test_void_and_restore(client, db_session, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _setup(client, h, pid)
    await client.post(f"{base}/roll", json={"target_id": tid, "count": 5}, headers=h)
    r2 = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    before = await _prog(client, h, pid, sid, tid)
    assert before["rolls"] == 8 and before["pt_spent"] == 800
    ref = f"d{r2['draw_id']}"
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/void", headers=h)).json()
    assert d["voided"] is True and d["logs"][-1]["action"] == "void" and d["logs"][-1]["by"]
    after = await _prog(client, h, pid, sid, tid)
    assert after["rolls"] == 5 and after["pt_spent"] == 500  # 天井の数え・pt も戻る
    # 履歴: 既定は出ない（集計・CSV もこれ）、include_voided で印つきで出る
    assert (await _hist(client, h, pid))["total"] == 5
    hv = await _hist(client, h, pid, include_voided="true")
    assert hv["total"] == 8 and sum(1 for i in hv["items"] if i["voided"]) == 3 and all(i["draw_ref"] for i in hv["items"])
    # 二度は取り消せない、戻すと元どおり
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/void", headers=h)).status_code == 409
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/restore", headers=h)).json()
    assert d["voided"] is False and [g["action"] for g in d["logs"]] == ["void", "restore"]
    assert (await _prog(client, h, pid, sid, tid))["rolls"] == 8


async def test_void_restores_stock_and_exhaustible(client, db_session, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _setup(client, h, pid, mode="exhaustible_target")
    for k in ("fA", "fB", "fC"):
        f = await db_session.get(File, ids[k]); f.stock_quantity = 5
    await db_session.commit()
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    assert (await _prog(client, h, pid, sid, tid))["remaining"] == 0
    await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/void", headers=h)
    assert (await _prog(client, h, pid, sid, tid))["remaining"] == 3
    db_session.expire_all()
    assert [(await db_session.get(File, ids[k])).stock_quantity for k in ("fA", "fB", "fC")] == [5, 5, 5]
    # 受け取りページからも消える
    tok = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"][0]["dl_token"]
    page = (await client.get(f"/api/dl/{tok}")).json()
    assert page["files"] == [] and page["text_entries"] == []


async def test_old_rows_are_kept_with_mark(client, db_session, test_user_token, test_project, test_target):
    """古い形（1 連 1 行）の記録を直すと、古い行は消さずに印、中身は新しい形で持つ。"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _setup(client, h, pid)
    db_session.add_all([GachaRoll(gacha_set_id=sid, target_id=tid, gacha_prize_id=ids["A"], roll_number=n, pt_spent=100) for n in (1, 2)])
    await db_session.commit()
    hist = await _hist(client, h, pid)
    refs = sorted(i["draw_ref"] for i in hist["items"])
    assert all(x.startswith("r") for x in refs) and len(refs) == 2
    d = (await client.post(f"/api/projects/{pid}/draws/{refs[0]}/adjust", json={"prize_id": ids["A"], "count": 3}, headers=h)).json()
    assert d["ref"].startswith("d") and d["items"][0]["count"] == 3
    db_session.expire_all()
    rows = (await db_session.scalars(select(GachaRoll).where(GachaRoll.gacha_set_id == sid))).all()
    assert len(rows) == 2 and sum(1 for r in rows if r.voided_at is not None) == 1  # 消していない
    p = await _prog(client, h, pid, sid, tid)
    assert p["rolls"] == 4 and p["pt_spent"] == 200  # 足した 2 個は値段 0
    nums = [i["roll_number"] for i in (await _hist(client, h, pid))["items"]]
    assert len(nums) == len(set(nums)) == 4  # 番号はぶつからない


async def test_adjust_convert_transfer(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, t1, t2 = test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _setup(client, h, pid)
    f = await db_session.get(File, ids["fB"]); f.stock_quantity = 1
    await db_session.commit()
    r = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 6}, headers=h)).json()
    ref = f"d{r['draw_id']}"
    d = (await client.get(f"/api/projects/{pid}/draws/{ref}", headers=h)).json()
    n = {it["prize_id"]: it["count"] for it in d["items"]}
    a = n.get(ids["A"], 0)
    # 個数: A を a+1 個に
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["A"], "count": a + 1}, headers=h)).json()
    assert {it["prize_id"]: it["count"] for it in d["items"]}[ids["A"]] == a + 1 and d["rolls"] == 7
    # 変換: A を 1 個 C に
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/convert", json={"from_prize_id": ids["A"], "to_prize_id": ids["C"], "count": 1}, headers=h)).json()
    m = {it["prize_id"]: it["count"] for it in d["items"]}
    assert m.get(ids["A"], 0) == a and d["rolls"] == 7
    # 在庫の無い景品へは替えられない（B は 1 個、出ていればもう 0）
    db_session.expire_all()
    fb = await db_session.get(File, ids["fB"])
    if fb.stock_quantity == 0:
        assert (await client.post(f"/api/projects/{pid}/draws/{ref}/convert", json={"from_prize_id": ids["C"], "to_prize_id": ids["B"], "count": 1}, headers=h)).status_code == 409
    # 譲渡: C を 1 個 t2 へ（pt は動かない）
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/transfer", json={"target_id": t2, "prize_id": ids["C"], "count": 1}, headers=h)).json()
    assert d["rolls"] == 6
    assert (await _prog(client, h, pid, sid, t2))["rolls"] == 1 and (await _prog(client, h, pid, sid, t2))["pt_spent"] == 0
    # 譲渡: 引きごと t2 へ（pt も）
    d = (await client.post(f"/api/projects/{pid}/draws/{ref}/transfer", json={"target_id": t2}, headers=h)).json()
    assert d["target_id"] == t2
    p1, p2 = await _prog(client, h, pid, sid, t1), await _prog(client, h, pid, sid, t2)
    assert p1["rolls"] == 0 and p1["pt_spent"] == 0 and p2["rolls"] == 7 and p2["pt_spent"] == 600
    acts = [g["action"] for g in d["logs"]]
    assert acts == ["adjust", "convert", "transfer", "transfer"]
    assert await db_session.scalar(select(func.count(GachaDrawLog.id))) == 4


async def test_other_project_and_resend(client, db_session, test_user_token, test_other_user_token, test_project, test_target, monkeypatch):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "送り先の人"}, headers=h)).json()["id"]
    sid, base, ids = await _setup(client, h, pid)
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 2}, headers=h)).json()
    ref = f"d{r['draw_id']}"
    oh = {"Authorization": f"Bearer {test_other_user_token}"}
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/void", headers=oh)).status_code == 403
    assert (await client.get(f"/api/projects/{pid}/draws/d999999", headers=h)).status_code == 404
    # 送り先が無ければ 409、あれば今の Bot の送り方で送る（Discord は差し替え）
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/resend", headers=h)).status_code == 409
    from app.services import discord_bot
    from app.models.listener import Listener
    from app.models.target import Target
    t = await db_session.get(Target, tid)
    lis = await db_session.get(Listener, t.listener_id)
    # 送り先はメンバー × サーバー、送るサーバーはプロジェクトが選ぶ（2026-11-23 案 A）
    from app.models.discord_guild import DiscordGuild, ListenerDiscordChannel
    from app.models.project import Project
    db_session.add(DiscordGuild(owner_id=lis.owner_id, guild_id="9"))
    db_session.add(ListenerDiscordChannel(listener_id=lis.id, guild_id="9", channel_id="123"))
    await db_session.commit()
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/resend", headers=h)).status_code == 409  # サーバーを選んでいない
    (await db_session.get(Project, pid)).discord_send_guild_id = "9"
    await db_session.commit()
    sent = []

    async def fake(pid_, tid_, payload, payload_no_link=None):
        sent.append(payload)
    monkeypatch.setattr(discord_bot, "enabled", lambda: True)
    monkeypatch.setattr(discord_bot, "send_if_set", fake)
    rr = await client.post(f"/api/projects/{pid}/draws/{ref}/resend", headers=h)
    assert rr.status_code == 200 and len(sent) == 1 and "2連" in sent[0]["embeds"][0]["title"]


async def test_delete_set_and_project_after_edits(client, db_session, test_user_token, test_project, test_target):
    """直した記録（gacha_draw_logs）があってもガチャ・プロジェクトを消せる（外部キーで止まらない）。"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _setup(client, h, pid)
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 2}, headers=h)).json()
    await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/void", headers=h)
    sid2, base2, _ = await _setup(client, h, pid)
    r2 = (await client.post(f"{base2}/roll", json={"target_id": tid, "count": 2}, headers=h)).json()
    await client.post(f"/api/projects/{pid}/draws/d{r2['draw_id']}/void", headers=h)
    assert (await client.delete(base, headers=h)).status_code in (200, 204)
    assert (await client.delete(f"/api/projects/{pid}", headers=h)).status_code in (200, 204)
    assert await db_session.scalar(select(func.count(GachaDrawLog.id))) == 0
