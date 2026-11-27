from app.models.file import File
from app.models.target import Target
from app.routers import targets as targets_router


def _target(project_id, name, suffix):
    return Target(
        project_id=project_id,
        name=name,
        dl_token=f"example-token-{suffix}",
        short_code=suffix[:16],
    )


def _file(project_id, owner_id, name, mime_type):
    return File(
        project_id=project_id,
        owner_id=owner_id,
        filename=name,
        original_name=name,
        file_path=f"/tmp/example-{name}",
        file_size=10,
        mime_type=mime_type,
        uploaded_by=owner_id,
    )


async def test_targets_search_and_paginate_list(client, db_session, test_project, test_user_token, auth_headers):
    for number in range(5):
        db_session.add(_target(test_project.id, f"Search target {number:02d}", f"target-{number:02d}"))
    db_session.add(_target(test_project.id, "Unmatched", "target-other"))
    await db_session.commit()

    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        params={"q": "Search", "page": 2, "page_size": 2},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 5
    assert [item["name"] for item in body["items"]] == ["Search target 02", "Search target 03"]


async def test_targets_listing_aggregates_prize_stats_without_n_plus_one(
    client, db_session, test_project, test_user_token, auth_headers, monkeypatch
):
    for number in range(5):
        db_session.add(_target(test_project.id, f"Stats target {number:02d}", f"stats-{number:02d}"))
    await db_session.commit()
    calls = 0

    async def aggregate_stats(db_session, target_id):
        nonlocal calls
        calls += 1
        return {"prize_count": 2, "file_count": 1, "file_ids": [1]}

    monkeypatch.setattr(targets_router, "get_target_prize_stats", aggregate_stats)

    response = await client.get(
        f"/api/projects/{test_project.id}/targets", headers=auth_headers(test_user_token)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 5
    assert calls <= 2
    assert all(item["prize_count"] == 2 for item in body["items"])


async def test_library_files_filter_by_media_type(
    client,
    db_session,
    test_project,
    test_other_project,
    test_user,
    test_other_user,
    test_user_token,
    auth_headers,
):
    db_session.add_all(
        [
            _file(test_project.id, test_user.id, "image.png", "image/png"),
            _file(test_project.id, test_user.id, "video.mp4", "video/mp4"),
            _file(test_project.id, test_user.id, "audio.mp3", "audio/mpeg"),
            _file(test_project.id, test_user.id, "document.pdf", "application/pdf"),
            _file(test_other_project.id, test_other_user.id, "foreign.png", "image/png"),
        ]
    )
    await db_session.commit()

    response = await client.get(
        "/api/files", params={"media": "image"}, headers=auth_headers(test_user_token)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert [item["original_name"] for item in body["items"]] == ["image.png"]


async def test_project_files_filter_by_media_type_and_stay_project_private(
    client,
    db_session,
    test_project,
    test_other_project,
    test_user,
    test_other_user,
    test_user_token,
    test_other_user_token,
    auth_headers,
):
    db_session.add_all(
        [
            _file(test_project.id, test_user.id, "own-image.png", "image/png"),
            _file(test_project.id, test_user.id, "own-video.mp4", "video/mp4"),
            _file(test_other_project.id, test_other_user.id, "foreign-image.png", "image/png"),
        ]
    )
    await db_session.commit()

    response = await client.get(
        f"/api/projects/{test_project.id}/files",
        params={"media": "image"},
        headers=auth_headers(test_user_token),
    )
    foreign_response = await client.get(
        f"/api/projects/{test_other_project.id}/files",
        params={"media": "image"},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["original_name"] == "own-image.png"
    assert foreign_response.status_code == 403
