"""無料の引き（is_free_draw）と残高の消費（use_balance）を一緒に送ったときの請求（#447）。

値段のあるガチャで無料の回を引いたのに、回は 0 pt で保存される一方で
応答の pt_spent が満額になり、残高から満額が引かれていた。
無料の回は残高を変えず、消費の記録も作らない。有料の回の消費は今までどおり。
"""


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _priced_gacha(
    client,
    token: str,
    project_id: int,
    *,
    balance: int = 500,
    pt_per_roll: int = 100,
    bundles=None,
):
    """値段のあるガチャと、残高を持った参加者を API で作る。"""
    h = _auth(token)
    body = {
        "name": "example-free-draw-gacha",
        "draw_mode": "repeatable",
        "probability_mode": "weight",
        "pt_per_roll": pt_per_roll,
    }
    if bundles is not None:
        body["bundles"] = bundles
    gacha = (await client.post(f"/api/projects/{project_id}/gacha-sets", json=body, headers=h)).json()
    assert "id" in gacha, gacha
    base = f"/api/projects/{project_id}/gacha-sets/{gacha['id']}"

    file = (await client.post(
        f"/api/projects/{project_id}/files/text",
        json={"label": "example-prize", "content": "example-prize-content"},
        headers=h,
    )).json()
    prize = await client.post(
        f"{base}/prizes",
        json={"name": "example-prize", "weight": 1, "file_id": file["id"]},
        headers=h,
    )
    assert prize.status_code == 201, prize.text
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200

    target = (await client.post(
        f"/api/projects/{project_id}/targets",
        json={"name": "example-listener"},
        headers=h,
    )).json()
    assert target["listener_id"] is not None, target
    entry = await client.post(
        f"/api/listeners/{target['listener_id']}/pt-entries",
        json={"pt": balance},
        headers=h,
    )
    assert entry.status_code == 201, entry.text
    return base, h, target, target["listener_id"]


async def _balance(client, h: dict, listener_id: int) -> int:
    r = await client.get(f"/api/listeners/{listener_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["pt_balance"]


async def test_free_draw_with_balance_keeps_balance(
    client,
    test_user_token,
    test_project,
):
    base, h, target, listener_id = await _priced_gacha(
        client, test_user_token, test_project.id, balance=500
    )

    r = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "count": 3, "is_free_draw": True, "use_balance": True},
        headers=h,
    )

    assert r.status_code == 200, r.text
    assert await _balance(client, h, listener_id) == 500


async def test_free_draw_with_balance_adds_no_consumption_entry(
    client,
    test_user_token,
    test_project,
):
    base, h, target, listener_id = await _priced_gacha(
        client, test_user_token, test_project.id, balance=500
    )

    r = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "count": 3, "is_free_draw": True, "use_balance": True},
        headers=h,
    )

    assert r.status_code == 200, r.text
    entries = (await client.get(f"/api/listeners/{listener_id}/pt-entries", headers=h)).json()
    assert [e for e in entries["items"] if e["draw_id"] is not None] == []


async def test_free_draw_with_balance_and_bundle_keeps_balance(
    client,
    test_user_token,
    test_project,
):
    base, h, target, listener_id = await _priced_gacha(
        client,
        test_user_token,
        test_project.id,
        balance=2000,
        pt_per_roll=100,
        bundles=[{"pt": 1000, "rolls": 11}],
    )

    r = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "count": 12, "is_free_draw": True, "use_balance": True},
        headers=h,
    )

    assert r.status_code == 200, r.text
    assert await _balance(client, h, listener_id) == 2000


async def test_free_draw_with_pt_and_balance_keeps_balance(
    client,
    test_user_token,
    test_project,
):
    base, h, target, listener_id = await _priced_gacha(
        client, test_user_token, test_project.id, balance=500, pt_per_roll=100
    )

    r = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "pt": 300, "is_free_draw": True, "use_balance": True},
        headers=h,
    )

    assert r.status_code == 200, r.text
    assert await _balance(client, h, listener_id) == 500


async def test_paid_draw_with_balance_still_deducts_cost(
    client,
    test_user_token,
    test_project,
):
    base, h, target, listener_id = await _priced_gacha(
        client, test_user_token, test_project.id, balance=500
    )

    r = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "count": 3, "use_balance": True},
        headers=h,
    )

    assert r.status_code == 200, r.text
    assert await _balance(client, h, listener_id) == 200


async def test_free_then_paid_draw_deducts_only_paid_cost(
    client,
    test_user_token,
    test_project,
):
    base, h, target, listener_id = await _priced_gacha(
        client, test_user_token, test_project.id, balance=500
    )

    free = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "count": 3, "is_free_draw": True, "use_balance": True},
        headers=h,
    )
    assert free.status_code == 200, free.text
    paid = await client.post(
        f"{base}/roll",
        json={"target_id": target["id"], "count": 2, "use_balance": True},
        headers=h,
    )
    assert paid.status_code == 200, paid.text

    assert await _balance(client, h, listener_id) == 300
