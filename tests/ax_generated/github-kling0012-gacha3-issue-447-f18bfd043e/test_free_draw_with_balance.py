"""無料で引くと残高を使う指定を一緒に送ったときの課金（利用者報告 2026-12-12）。"""


async def _setup_paid_gacha(client, token, project_id):
    """1 連 10pt のガチャを作る。抽選はファイルを要求しない当たりにして外部依存を避ける。"""
    headers = {"Authorization": f"Bearer {token}"}
    gacha_set = (
        await client.post(
            f"/api/projects/{project_id}/gacha-sets",
            json={"name": "課金ガチャ", "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": 10},
            headers=headers,
        )
    ).json()
    base = f"/api/projects/{project_id}/gacha-sets/{gacha_set['id']}"
    response = await client.post(
        f"{base}/prizes",
        json={"name": "はずれ", "weight": 100, "is_lose": True, "lose_message": "はずれ"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    response = await client.post(f"{base}/activate", headers=headers)
    assert response.status_code == 200, response.text
    return base, headers


async def _person_and_balance(client, headers, project_id, name="ゆき", balance=100):
    person = (
        await client.post(
            f"/api/projects/{project_id}/targets",
            json={"name": name},
            headers=headers,
        )
    ).json()
    response = await client.post(
        f"/api/listeners/{person['listener_id']}/pt-entries",
        json={"pt": balance},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return person


async def _balance(client, headers, listener_id):
    response = await client.get(f"/api/listeners/{listener_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["pt_balance"]


async def test_roll_free_draw_with_use_balance_keeps_balance(
    client,
    test_user_token,
    test_project,
):
    base, headers = await _setup_paid_gacha(client, test_user_token, test_project.id)
    person = await _person_and_balance(client, headers, test_project.id)

    response = await client.post(
        f"{base}/roll?detail=rolls",
        json={
            "target_id": person["id"],
            "count": 3,
            "is_free_draw": True,
            "use_balance": True,
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert await _balance(client, headers, person["listener_id"]) == 100


async def test_roll_free_draw_with_use_balance_reports_zero_spent(
    client,
    test_user_token,
    test_project,
):
    base, headers = await _setup_paid_gacha(client, test_user_token, test_project.id)
    person = await _person_and_balance(client, headers, test_project.id)

    response = await client.post(
        f"{base}/roll?detail=rolls",
        json={
            "target_id": person["id"],
            "count": 3,
            "is_free_draw": True,
            "use_balance": True,
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["pt_spent"] == 0


async def test_roll_paid_draw_with_use_balance_still_consumes_balance(
    client,
    test_user_token,
    test_project,
):
    base, headers = await _setup_paid_gacha(client, test_user_token, test_project.id)
    person = await _person_and_balance(client, headers, test_project.id)

    response = await client.post(
        f"{base}/roll?detail=rolls",
        json={
            "target_id": person["id"],
            "count": 3,
            "is_free_draw": False,
            "use_balance": True,
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["pt_spent"] == 30
    assert await _balance(client, headers, person["listener_id"]) == 70
