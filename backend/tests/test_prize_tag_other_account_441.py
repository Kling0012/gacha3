"""#441: 景品・天井の決まりに、ほかのアカウント（ほかのイベント）のレアリティや無いレアリティを付けられない。"""


def H(token):
    return {"Authorization": f"Bearer {token}"}


async def _tags(client, h, pid, sid):
    return {t["name"]: t for t in (await client.get(f"/api/projects/{pid}/tags?gacha_set_id={sid}", headers=h)).json()["items"]}


async def _event_with_set(client, h, tags):
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    r = await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "S", "draw_mode": "repeatable", "tags": tags}, headers=h)
    assert r.status_code == 201, r.text
    return pid, r.json()["id"]


async def _setup(client, test_user_token, test_other_user_token):
    a, b = H(test_user_token), H(test_other_user_token)
    pid_b, sid_b = await _event_with_set(client, b, [{"name": "B秘密", "color": "#123456", "sort_order": 1}])
    other_tag = (await _tags(client, b, pid_b, sid_b))["B秘密"]["id"]
    pid_a, sid_a = await _event_with_set(client, a, [{"name": "SSR", "sort_order": 1}])
    return a, pid_a, sid_a, other_tag, pid_b


async def test_add_prize_with_other_accounts_tag_is_404(client, test_user_token, test_other_user_token):
    a, pid, sid, other_tag, _ = await _setup(client, test_user_token, test_other_user_token)
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "tag_id": other_tag}, headers=a)
    assert r.status_code == 404, r.text
    assert "B秘密" not in r.text
    assert (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=a)).json()["prizes"] == []


async def test_add_prize_with_missing_tag_is_404(client, test_user_token, test_other_user_token):
    a, pid, sid, _, _ = await _setup(client, test_user_token, test_other_user_token)
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "tag_id": 999999}, headers=a)
    assert r.status_code == 404, r.text


async def test_update_prize_with_other_accounts_tag_is_404(client, test_user_token, test_other_user_token):
    a, pid, sid, other_tag, _ = await _setup(client, test_user_token, test_other_user_token)
    own = (await _tags(client, a, pid, sid))["SSR"]["id"]
    prize = (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "tag_id": own}, headers=a)).json()
    r = await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}/prizes/{prize['id']}", json={"tag_id": other_tag}, headers=a)
    assert r.status_code == 404, r.text
    got = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=a)).json()["prizes"][0]
    assert got["tag_id"] == own


async def test_bulk_edit_with_other_accounts_tag_is_404(client, test_user_token, test_other_user_token):
    a, pid, sid, other_tag, _ = await _setup(client, test_user_token, test_other_user_token)
    own = (await _tags(client, a, pid, sid))["SSR"]["id"]
    prize = (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "tag_id": own}, headers=a)).json()
    r = await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}/prizes/bulk", json={"ids": [prize["id"]], "tag_id": other_tag}, headers=a)
    assert r.status_code == 404, r.text
    got = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=a)).json()["prizes"][0]
    assert got["tag_id"] == own


async def test_pity_rule_with_other_accounts_tag_is_404(client, test_user_token, test_other_user_token):
    a, pid, sid, other_tag, _ = await _setup(client, test_user_token, test_other_user_token)
    rules = [{"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "tag_ids": [other_tag]}]
    r = await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"pity_enabled": True, "pity_rules": rules}, headers=a)
    assert r.status_code == 404, r.text
