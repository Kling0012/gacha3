import pytest
from types import SimpleNamespace

from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.services import download as download_service


def build_download_info_response(target, project, streamer, files):
    builder = getattr(download_service, "build_download_info_response", None)
    if builder is None:
        pytest.fail("build_download_info_response is not implemented")
    return builder(target, project, streamer, files)


def active_target():
    return Target(name="Viewer1", is_archived=False)


def archived_target():
    return Target(
        archived_name="ArchivedViewer_20261118",
        is_archived=True,
    )


def project():
    return Project(name="Test Project")


def streamer():
    return User(username="testuser", email="test@example.com")


def file_with_id(file_id):
    return SimpleNamespace(
        id=file_id,
        original_name=f"prize-{file_id}.png",
        file_size=1024 * file_id,
    )


async def test_download_info_active_target_returns_project_name():
    response = build_download_info_response(
        active_target(),
        project(),
        streamer(),
        [],
    )

    assert response["project_name"] == "Test Project"


async def test_download_info_active_target_returns_streamer_name():
    response = build_download_info_response(
        active_target(),
        project(),
        streamer(),
        [],
    )

    assert response["streamer_name"] == "testuser"


async def test_download_info_active_target_does_not_expose_email():
    response = build_download_info_response(
        active_target(),
        project(),
        streamer(),
        [],
    )

    assert "email" not in response
    assert all("test@example.com" not in str(value) for value in response.values())


async def test_download_info_active_target_keeps_existing_contract():
    response = build_download_info_response(
        active_target(),
        project(),
        streamer(),
        [file_with_id(1), file_with_id(2)],
    )

    assert response == {
        "target_name": "Viewer1",
        "project_name": "Test Project",
        "streamer_name": "testuser",
        "is_archived": False,
        "file_count": 2,
        "files": [
            {"id": 1, "original_name": "prize-1.png", "file_size": 1024},
            {"id": 2, "original_name": "prize-2.png", "file_size": 2048},
        ],
    }


async def test_download_info_archived_target_keeps_existing_contract():
    response = build_download_info_response(
        archived_target(),
        project(),
        streamer(),
        [file_with_id(1)],
    )

    assert response == {
        "target_name": "ArchivedViewer_20261118",
        "is_archived": True,
        "message": "このリンクは無効化されています",
    }


async def test_download_info_archived_target_does_not_expose_names():
    response = build_download_info_response(
        archived_target(),
        project(),
        streamer(),
        [],
    )

    assert "project_name" not in response
    assert "streamer_name" not in response
    assert "Test Project" not in str(response)
    assert "testuser" not in str(response)


async def test_download_info_archived_target_does_not_expose_email():
    response = build_download_info_response(
        archived_target(),
        project(),
        streamer(),
        [],
    )

    assert "email" not in response
    assert all("test@example.com" not in str(value) for value in response.values())


