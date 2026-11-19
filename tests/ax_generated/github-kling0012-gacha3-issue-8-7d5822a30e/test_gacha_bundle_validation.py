from app.models.gacha import GachaSet


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _set_url(project_id: int, gacha_set_id: int | None = None) -> str:
    if gacha_set_id is None:
        return f"/api/projects/{project_id}/gacha-sets"
    return f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}"


def _copy_url(project_id: int, gacha_set_id: int) -> str:
    return _set_url(project_id, gacha_set_id) + "/copy"


def _assert_bundle_rejection(response, bundle_count: int, bundle_price: int) -> None:
    assert response.status_code == 422
    response_text = response.text
    assert str(bundle_count) in response_text
    assert str(bundle_price) in response_text


async def test_create_bundle_with_minimum_rolls_and_discount_persists(
    client,
    db_session,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Discounted Bundle",
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 199,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    body = response.json()
    assert body.get("bundle_count") == 2
    assert body.get("bundle_price") == 199

    gacha_set = await db_session.get(GachaSet, body["id"])
    assert getattr(gacha_set, "bundle_count", None) == 2
    assert getattr(gacha_set, "bundle_price", None) == 199


async def test_create_bundle_rejects_fewer_than_two_rolls(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Single Roll Bundle",
            "pt_per_roll": 100,
            "bundle_count": 1,
            "bundle_price": 99,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 1, 99)


async def test_create_bundle_rejects_non_positive_price(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Free Bundle",
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 0,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 2, 0)


async def test_create_bundle_rejects_price_equal_to_individual_total(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Equal Price Bundle",
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 200,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 2, 200)


async def test_create_bundle_rejects_price_above_individual_total(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Premium Bundle",
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 201,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 2, 201)


async def test_update_bundle_with_minimum_rolls_and_discount_persists(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 199,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body.get("bundle_count") == 2
    assert body.get("bundle_price") == 199

    await db_session.refresh(test_gacha_set)
    assert getattr(test_gacha_set, "bundle_count", None) == 2
    assert getattr(test_gacha_set, "bundle_price", None) == 199


async def test_update_bundle_rejects_fewer_than_two_rolls(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundle_count": 1,
            "bundle_price": 99,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 1, 99)


async def test_update_bundle_rejects_non_positive_price(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 0,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 2, 0)


async def test_update_bundle_rejects_price_equal_to_individual_total(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 200,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 2, 200)


async def test_update_bundle_rejects_price_above_individual_total(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 201,
        },
        headers=_headers(test_user_token),
    )

    _assert_bundle_rejection(response, 2, 201)


async def test_copy_bundle_carries_roll_and_bundle_prices(
    client,
    test_user_token,
    test_project,
):
    created = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Bundle Source",
            "pt_per_roll": 100,
            "bundle_count": 2,
            "bundle_price": 199,
        },
        headers=_headers(test_user_token),
    )
    assert created.status_code == 201

    response = await client.post(
        _copy_url(test_project.id, created.json()["id"]),
        json={"name": "Bundle Copy"},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    body = response.json()
    assert body.get("pt_per_roll") == 100
    assert body.get("bundle_count") == 2
    assert body.get("bundle_price") == 199
