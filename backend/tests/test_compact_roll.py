"""引いた結果は景品ごとのまとめで返す（2026-11-22 軽量化）。1 連 1 個の一覧は ?detail=rolls の時だけ。JSON は gzip。"""
import random

from tests.test_p0_integration import _setup


async def test_default_is_items_and_matches_detail(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, pt_per_roll=300, bundle=(11, 3000), weights=(9, 1))
    random.seed(5)
    d = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 500}, headers=h)).json()
    assert "results" not in d
    assert sum(i["count"] for i in d["items"]) == d["total_rolls"] == 500
    assert {i["prize_id"] for i in d["items"]} <= {ids["common"]["id"], ids["rare"]["id"]}
    assert d["pt_spent"] > 0 and d["summary"]["total_rolls"] == 500

    # 同じ種なら、まとめは 1 連 1 個の一覧を数えた物と同じ（並びは最初に出た順）
    base2 = base
    t2 = (await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "比べる人"}, headers=h)).json()
    random.seed(5)
    full = (await client.post(f"{base2}/test-roll?detail=rolls", json={"target_id": t2["id"], "count": 500}, headers=h)).json()
    random.seed(5)
    short = (await client.post(f"{base2}/test-roll", json={"target_id": t2["id"], "count": 500}, headers=h)).json()
    assert len(full["results"]) == 500 and "results" not in short
    order, counts = [], {}
    for r in full["results"]:
        if r["prize_id"] not in counts:
            order.append(r["prize_id"])
        counts[r["prize_id"]] = counts.get(r["prize_id"], 0) + 1
    assert [i["prize_id"] for i in short["items"]] == order
    assert {i["prize_id"]: i["count"] for i in short["items"]} == counts
    assert full["items"] == short["items"]
    new = {i["prize_id"]: i["is_new"] for i in short["items"]}
    assert all(new.values())  # 比べる人ははじめて


async def test_json_is_gzipped_but_files_are_not(client, test_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 300}, headers={**h, "Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
    assert len(r.json()["results"]) == 300  # 読む側からは今までどおり
    info = await client.get(f"/api/download/{test_target.dl_token}/info", headers={"Accept-Encoding": "gzip"})
    assert info.status_code == 200


async def test_gzip_skips_file_downloads():
    import httpx
    from starlette.applications import Starlette
    from starlette.responses import Response
    from starlette.routing import Route
    from app.main import JsonGZipMiddleware

    async def big(request):
        return Response(b"x" * 50_000, media_type="application/octet-stream")
    inner = Starlette(routes=[Route("/{p:path}", big)])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=JsonGZipMiddleware(inner)), base_url="http://t") as c:
        for path, gz in [("/api/projects/1/history", True), ("/api/download/tok/info", True), ("/api/download/tok", False),
                         ("/api/download/tok/file/3", False), ("/assets/a.js", False)]:
            r = await c.get(path, headers={"Accept-Encoding": "gzip"})
            assert (r.headers.get("content-encoding") == "gzip") is gz, path
            assert len(r.content) == 50_000
