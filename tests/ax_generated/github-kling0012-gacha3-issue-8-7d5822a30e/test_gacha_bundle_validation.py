import json


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _set_url(project_id: int, gacha_set_id: int | None = None) -> str:
    if gacha_set_id is None:
        return f"/api/projects/{project_id}/gacha-sets"
    return f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}"


def _detail_text(response) -> str:
    return json.dumps(response.json().get("detail", ""), ensure_ascii=False).lower()


def _assert_bundles_echoed(body: dict, bundles: list[dict]) -> None:
    echoed = body.get("bundles")
    assert isinstance(echoed, list)
    assert len(echoed) == len(bundles)
    for actual, expected in zip(echoed, bundles):
        assert actual.get("rolls") == expected["rolls"]
        assert actual.get("pt") == expected["pt"]


async def _create_set(
    client,
    token: str,
    project_id: int,
    *,
    name: str,
    pt_per_roll: int | None = 10,
) -> int:
    payload = {"name": name}
    if pt_per_roll is not None:
        payload["pt_per_roll"] = pt_per_roll
    response = await client.post(
        _set_url(project_id),
        json=payload,
        headers=_headers(token),
    )
    assert response.status_code == 201
    return response.json()["id"]


async def test_create_gacha_set_valid_bundles_returns_201_and_echoes_bundles(
    client,
    test_user_token,
    test_project,
):
    bundles = [
        {"rolls": 2, "pt": 1},
        {"rolls": 10, "pt": 99},
    ]

    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Valid Bundles", "pt_per_roll": 10, "bundles": bundles},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    _assert_bundles_echoed(response.json(), bundles)


async def test_create_gacha_set_rejects_bundle_with_fewer_than_two_rolls(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Too Few Rolls",
            "pt_per_roll": 10,
            "bundles": [{"rolls": 1, "pt": 5}],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "rolls" in text


async def test_create_gacha_set_rejects_bundle_with_pt_below_one(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Zero Pt Bundle",
            "pt_per_roll": 10,
            "bundles": [{"rolls": 3, "pt": 0}],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "pt" in text


async def test_create_gacha_set_rejects_bundle_pt_equal_to_rolls_times_pt_per_roll(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Full Price Bundle",
            "pt_per_roll": 10,
            "bundles": [{"rolls": 3, "pt": 30}],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "pt" in text
    assert "rolls" in text


async def test_create_gacha_set_rejects_nonempty_bundles_when_pt_per_roll_is_null(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Missing Pt Per Roll",
            "bundles": [{"rolls": 3, "pt": 5}],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "pt_per_roll" in text


async def test_create_gacha_set_accepts_empty_bundles_without_pt_per_roll(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Empty Bundles", "bundles": []},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json().get("bundles") == []


async def test_update_gacha_set_valid_bundles_returns_200_and_echoes_bundles(
    client,
    test_user_token,
    test_project,
):
    gacha_set_id = await _create_set(
        client, test_user_token, test_project.id, name="Updatable Bundles"
    )
    bundles = [{"rolls": 2, "pt": 1}, {"rolls": 10, "pt": 99}]

    response = await client.patch(
        _set_url(test_project.id, gacha_set_id),
        json={"bundles": bundles},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    _assert_bundles_echoed(response.json(), bundles)


async def test_update_gacha_set_rejects_bundle_with_fewer_than_two_rolls(
    client,
    test_user_token,
    test_project,
):
    gacha_set_id = await _create_set(
        client, test_user_token, test_project.id, name="Update Too Few Rolls"
    )

    response = await client.patch(
        _set_url(test_project.id, gacha_set_id),
        json={"bundles": [{"rolls": 1, "pt": 5}]},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "rolls" in text


async def test_update_gacha_set_rejects_bundle_with_pt_below_one(
    client,
    test_user_token,
    test_project,
):
    gacha_set_id = await _create_set(
        client, test_user_token, test_project.id, name="Update Zero Pt"
    )

    response = await client.patch(
        _set_url(test_project.id, gacha_set_id),
        json={"bundles": [{"rolls": 3, "pt": 0}]},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "pt" in text


async def test_update_gacha_set_rejects_bundle_pt_equal_to_rolls_times_stored_pt_per_roll(
    client,
    test_user_token,
    test_project,
):
    gacha_set_id = await _create_set(
        client, test_user_token, test_project.id, name="Update Full Price"
    )

    response = await client.patch(
        _set_url(test_project.id, gacha_set_id),
        json={"bundles": [{"rolls": 3, "pt": 30}]},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "pt" in text
    assert "rolls" in text


async def test_update_gacha_set_rejects_nonempty_bundles_when_stored_pt_per_roll_is_null(
    client,
    test_user_token,
    test_project,
):
    gacha_set_id = await _create_set(
        client,
        test_user_token,
        test_project.id,
        name="Update Missing Pt Per Roll",
        pt_per_roll=None,
    )

    response = await client.patch(
        _set_url(test_project.id, gacha_set_id),
        json={"bundles": [{"rolls": 3, "pt": 5}]},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    text = _detail_text(response)
    assert "bundle" in text or "バンドル" in text
    assert "pt_per_roll" in text


async def test_create_gacha_set_invalid_bundle_error_identifies_failing_bundle(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Identify Failing Bundle",
            "pt_per_roll": 10,
            "bundles": [
                {"rolls": 3, "pt": 5},
                {"rolls": 1, "pt": 5},
            ],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    detail = response.json().get("detail")
    text = _detail_text(response)
    loc_identifies_second = any(
        isinstance(error, dict) and 1 in error.get("loc", [])
        for error in detail
        if isinstance(detail, list)
    ) if isinstance(detail, list) else False
    text_identifies_second = any(
        marker in text
        for marker in ("bundles[1]", "bundle 1", "bundle 2", "2番目")
    )
    assert loc_identifies_second or text_identifies_second
