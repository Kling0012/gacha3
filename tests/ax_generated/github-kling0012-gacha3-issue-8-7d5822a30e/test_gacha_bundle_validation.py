from app.models.gacha import GachaSet


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _set_url(project_id: int, gacha_set_id: int | None = None) -> str:
    if gacha_set_id is None:
        return f"/api/projects/{project_id}/gacha-sets"
    return f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}"


def _bundle(rolls: int, pt: int) -> dict:
    return {"rolls": rolls, "pt": pt}


def _assert_offending_bundle_is_identified(response: dict, bundle_index: int) -> None:
    details = response.get("detail")
    assert details
    rendered = str(details)
    assert "bundles" in rendered
    assert str(bundle_index) in rendered


async def _assert_saved_bundles(
    db_session,
    gacha_set_id: int,
    expected_bundles: list[dict],
) -> None:
    gacha_set = await db_session.get(GachaSet, gacha_set_id)
    assert gacha_set is not None
    assert hasattr(gacha_set, "bundles")
    assert gacha_set.bundles == expected_bundles


async def test_create_gacha_set_saves_fair_bundle(
    client,
    db_session,
    test_user_token,
    test_project,
):
    bundles = [_bundle(rolls=2, pt=180)]
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Fair Bundle Gacha",
            "pt_per_roll": 100,
            "bundles": bundles,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json().get("bundles") == bundles
    await _assert_saved_bundles(db_session, response.json()["id"], bundles)


async def test_create_gacha_set_rejects_overpriced_bundle_and_identifies_it(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Overpriced Bundle Gacha",
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=2, pt=200)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_create_gacha_set_rejects_bundle_priced_equal_to_individual_rolls(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Equal Price Bundle Gacha",
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=3, pt=300)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_create_gacha_set_rejects_bundle_with_single_roll(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Single Roll Bundle Gacha",
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=1, pt=90)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_create_gacha_set_rejects_bundle_with_non_positive_points(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Free Bundle Gacha",
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=2, pt=0)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_create_gacha_set_rejects_non_empty_bundles_without_per_roll_price(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={
            "name": "Bundle Without Price",
            "bundles": [_bundle(rolls=2, pt=180)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_update_gacha_set_saves_fair_bundle(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set,
):
    bundles = [_bundle(rolls=2, pt=180)]
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundles": bundles,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json().get("bundles") == bundles
    await _assert_saved_bundles(db_session, test_gacha_set.id, bundles)


async def test_update_gacha_set_rejects_overpriced_bundle_and_identifies_it(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=2, pt=200)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_update_gacha_set_rejects_bundle_priced_equal_to_individual_rolls(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=3, pt=300)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_update_gacha_set_rejects_bundle_with_single_roll(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=1, pt=90)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_update_gacha_set_rejects_bundle_with_non_positive_points(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={
            "pt_per_roll": 100,
            "bundles": [_bundle(rolls=2, pt=0)],
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)


async def test_update_gacha_set_rejects_non_empty_bundles_without_per_roll_price(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={"bundles": [_bundle(rolls=2, pt=180)]},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
    _assert_offending_bundle_is_identified(response.json(), 0)
