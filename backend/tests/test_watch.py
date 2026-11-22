"""ウォッチパーティー（C-9）。Redis が無い時の中のキューで確かめる。"""
import asyncio
import json

import pytest

from app.services import watch
from tests.test_discord_bot import _setup_roll


@pytest.fixture
def mem(monkeypatch):
    async def none():
        return None
    monkeypatch.setattr(watch, "_get_redis", none)
    watch._mem.clear()
    yield watch._mem
    watch._mem.clear()


def _log(code):
    return list(watch._mem.get(code, {}).get("log", []))


async def test_watch_start_roll_stop(client, test_user_token, test_other_user_token, test_project, mem):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    url = f"/api/projects/{pid}/watch"
    assert (await client.get(url, headers=h)).json() == {"on": False, "code": None}  # 既定はオフ
    assert (await client.get(url, headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 403
    assert (await client.get(f"/api/public/watch/{'a' * 22}")).status_code == 404
    sid = await _setup_roll(client, h, pid)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "みるく"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{sid}"
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert mem == {}  # 始めるまでは流さない

    w = (await client.put(url, json={"on": True}, headers=h)).json()
    code = w["code"]
    assert w["on"] and watch.PATTERN.match(code)
    assert (await client.get(f"/api/public/watch/{code}")).json() == {"on": True}  # ログイン不要
    await client.post(f"{base}/test-roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert _log(code) == []  # 試しの引きは流さない
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 3}, headers=h)
    (ev,) = _log(code)
    assert ev["member"] == "みるく" and ev["gacha"] == "テスト" and ev["rolls"] == 3
    assert [(i["prize_name"], i["count"]) for i in ev["items"]] == [("壁紙", 3)]
    s = json.dumps(ev)
    assert t["dl_token"] not in s and "/s/" not in s and "/dl/" not in s and "file_id" not in s  # 受け取りは出さない

    # 止める: 聞いている人に終わりを送り、URL は開いても終わり
    got = []

    async def listen():
        async for e in watch.events(code, after=ev["id"]):
            got.append(e)
            if e and e["type"] == "end":
                return
    task = asyncio.create_task(listen())
    await asyncio.sleep(0)
    assert (await client.put(url, json={"on": False}, headers=h)).json() == {"on": False, "code": code}
    await asyncio.wait_for(task, 1)
    assert got == [{"type": "end"}]
    assert (await client.get(f"/api/public/watch/{code}")).json() == {"on": False}
    assert (await client.get(f"/api/public/watch/{code}/events")).status_code == 404
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert len(_log(code)) == 1  # 止めている間は流さない

    # 始め直すと同じ URL（前の回の結果は出さない）、作り直すと古い URL は使えない
    assert (await client.put(url, json={"on": True}, headers=h)).json()["code"] == code
    assert _log(code) == []
    w2 = (await client.put(url, json={"on": True, "renew": True}, headers=h)).json()
    assert w2["on"] and w2["code"] != code
    assert (await client.get(f"/api/public/watch/{code}")).status_code == 404
    assert (await client.get(f"/api/public/watch/{w2['code']}")).json() == {"on": True}


async def test_events_resume_without_duplicates(mem):
    code = watch.new_code()
    for k in range(3):
        await watch.publish(code, {"type": "roll", "k": k})
    gen = watch.events(code, after=2)  # 繋ぎ直し: 2 番まで見た
    assert (await gen.__anext__())["id"] == 3
    nxt = asyncio.ensure_future(gen.__anext__())
    await asyncio.sleep(0)
    await watch.publish(code, {"type": "roll", "k": 3})
    assert (await asyncio.wait_for(nxt, 1))["id"] == 4
    await gen.aclose()
    assert mem[code]["subs"] == set()  # 閉じたら聞くのをやめる
    for k in range(watch.KEEP + 5):
        await watch.publish(code, {"type": "roll"})
    assert len(_log(code)) == watch.KEEP  # 覚えるのは最後の数件だけ


def test_payload_is_summary_only():
    items = [{"prize_id": 1, "prize_name": "壁紙", "is_lose": False, "lose_message": "x", "file_id": 9, "tag": {"id": 2, "name": "SSR", "color": "#f00", "sort_order": 1},
              "count": 9999, "is_new": True, "pity_count": 1, "pity_rule_indexes": [0]}]
    p = watch.payload({"target_name": "あお", "gacha_set_name": "G", "dl_url": "/dl/x", "share_url": "/s/y"}, items)
    assert p == {"type": "roll", "member": "あお", "gacha": "G", "rolls": 9999, "items": [
        {"prize_id": 1, "prize_name": "壁紙", "is_lose": False, "tag": items[0]["tag"], "count": 9999, "pity_count": 1}]}


async def test_events_stream_resumes_and_ends(client, test_user_token, test_project, mem):
    """SSE の口: Last-Event-ID の続きから出し、回すたびに 1 件、止めたら end を送って閉じる。"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    sid = await _setup_roll(client, h, pid)
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "みるく"}, headers=h)).json()["id"]
    roll = f"/api/projects/{pid}/gacha-sets/{sid}/roll"
    code = (await client.put(f"/api/projects/{pid}/watch", json={"on": True}, headers=h)).json()["code"]
    await client.post(roll, json={"target_id": tid, "count": 1}, headers=h)  # id 1: 見た分

    async def later():
        await asyncio.sleep(0.2)
        await client.post(roll, json={"target_id": tid, "count": 2}, headers=h)
        await client.put(f"/api/projects/{pid}/watch", json={"on": False}, headers=h)
    task = asyncio.create_task(later())
    res = await asyncio.wait_for(client.get(f"/api/public/watch/{code}/events", headers={"Last-Event-ID": "1"}), 5)
    await task
    assert res.headers["content-type"].startswith("text/event-stream")
    blocks = [b for b in res.text.split("\n\n") if b]
    assert blocks[0] == "retry: 3000"
    assert blocks[1].startswith("id: 2\ndata: ") and json.loads(blocks[1].split("data: ", 1)[1])["rolls"] == 2
    assert blocks[2] == 'data: {"type": "end"}' and len(blocks) == 3


class _FakePS:
    def __init__(self, hub):
        self.hub, self.q, self.chans = hub, asyncio.Queue(), set()

    async def subscribe(self, chan):
        self.chans.add(chan)
        self.hub.subs.append(self)

    async def get_message(self, ignore_subscribe_messages=True, timeout=None):
        try:
            return await asyncio.wait_for(self.q.get(), timeout)
        except asyncio.TimeoutError:
            return None

    async def reset(self):
        self.hub.subs.remove(self)
        self.hub.closed += 1


class _FakeRedis:
    """pubsub の本数を数えるための小さい偽物（lrange・publish・pubsub だけ）。"""
    def __init__(self):
        self.subs, self.opened, self.closed = [], 0, 0

    def pubsub(self):
        self.opened += 1
        return _FakePS(self)

    async def lrange(self, key, a, b):
        return []

    async def publish(self, chan, data):
        for ps in self.subs:
            if chan in ps.chans:
                ps.q.put_nowait({"type": "message", "data": data})


async def test_many_viewers_share_one_redis_connection(monkeypatch):
    """見る人が何人でも process ごと・共有 URL ごとに pubsub は 1 本。全員に届き、最後の人が抜けたら閉じる。"""
    r = _FakeRedis()

    async def get():
        return r
    monkeypatch.setattr(watch, "_get_redis", get)
    gens = [watch.events("abc") for _ in range(5)]
    first = [asyncio.ensure_future(g.__anext__()) for g in gens]
    await asyncio.sleep(0.05)
    assert r.opened == 1
    await r.publish("watch:abc", json.dumps({"id": 1, "type": "roll"}))
    got = await asyncio.gather(*first)
    assert [x["id"] for x in got] == [1] * 5
    for g in gens:
        await g.aclose()
    await asyncio.sleep(0.05)
    assert r.closed == 1 and not r.subs
