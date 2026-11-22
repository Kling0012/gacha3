"""個別の景品をまとめて足す: 2 つ目以降も保存される（JSON の list をその場で書き換えていた）。"""


async def test_add_several_common_files(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "p"}, headers=h)).json()["id"]
    fids = [(await client.post(f"/api/projects/{pid}/files/text", json={"label": n, "content": "x"}, headers=h)).json()["id"] for n in ("a", "b", "c")]
    tj = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()
    tid, tok = tj["id"], tj["dl_token"]
    for f in fids:
        r = await client.post(f"/api/projects/{pid}/targets/{tid}/common-files", json={"file_id": f}, headers=h)
        assert r.status_code == 200, r.text

    async def names():
        # 受け取りページの中身（実際に保存された個別の景品）で確かめる
        d = (await client.get(f"/api/dl/{tok}")).json()
        return sorted(x["original_name"] for x in d["common_files"] + d["common_text_entries"])

    assert await names() == ["a", "b", "c"]
    await client.request("DELETE", f"/api/projects/{pid}/targets/{tid}/common-files", json={"file_id": fids[1]}, headers=h)
    assert await names() == ["a", "c"]
