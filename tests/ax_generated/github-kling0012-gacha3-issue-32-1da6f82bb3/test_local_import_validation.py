"""Validation contract for the project-scoped local import endpoint.

Contract:
- Endpoint: POST /api/projects/{project_id}/import/local
- Body: a versioned ``gacha3-local`` document containing ``listeners`` and
  ``gachas``. Each gacha contains ``prizes``. Prizes reference existing files
  in the target project by ``file_id``.
- Limits are configured through ``settings.IMPORT_MAX_GACHAS``,
  ``settings.IMPORT_MAX_PRIZES`` and ``settings.IMPORT_MAX_LISTENERS``.
- Every validation failure must return HTTP 422 and must not persist any part
  of the rejected document.

The tests below intentionally use only the public HTTP API and the existing
DB models. They therefore fail on the missing endpoint rather than on an
import error while the implementation is absent.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.file import File
from app.models.gacha import GachaPrize, GachaSet
from app.models.project import Project
from app.models.target import Target


IMPORT_FORMAT = "gacha3-local"
IMPORT_VERSION = 1


def _import_url(project_id: int) -> str:
    return f"/api/projects/{project_id}/import/local"


def _prize(file_id: int, name: str = "Prize A", weight: int = 10) -> dict:
    return {
        "name": name,
        "weight": weight,
        "is_lose": False,
        "file_id": file_id,
    }


def _gacha(
    file_id: int,
    name: str = "Imported Gacha",
    prizes: list | None = None,
    pity_enabled: bool = False,
    pity_count: int | None = None,
) -> dict:
    return {
        "name": name,
        "draw_mode": "repeatable",
        "probability_mode": "weight",
        "pity_enabled": pity_enabled,
        "pity_count": pity_count,
        "prizes": prizes if prizes is not None else [_prize(file_id)],
    }


def _payload(file_id: int, **overrides) -> dict:
    payload = {
        "format": IMPORT_FORMAT,
        "version": IMPORT_VERSION,
        "listeners": [{"name": "Listener A"}],
        "gachas": [_gacha(file_id)],
    }
    payload.update(overrides)
    return payload


def _set_import_limits(
    monkeypatch: pytest.MonkeyPatch,
    *,
    gachas: int = 50,
    prizes: int = 500,
    listeners: int = 500,
) -> None:
    monkeypatch.setitem(settings.__dict__, "IMPORT_MAX_GACHAS", gachas)
    monkeypatch.setitem(settings.__dict__, "IMPORT_MAX_PRIZES", prizes)
    monkeypatch.setitem(settings.__dict__, "IMPORT_MAX_LISTENERS", listeners)


async def _post_import(
    client: AsyncClient,
    token: str,
    project: Project,
    payload: dict,
):
    return await client.post(
        _import_url(project.id),
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )


async def _count(db_session: AsyncSession, model, *conditions) -> int:
    statement = select(func.count()).select_from(model)
    for condition in conditions:
        statement = statement.where(condition)
    result = await db_session.execute(statement)
    return result.scalar_one()


# ============== Malformed document ==============

@pytest.mark.asyncio
async def test_local_import_wrong_format_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    response = await _post_import(
        client,
        test_user_token,
        test_project,
        _payload(test_file.id, format="example-other-format"),
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_local_import_unsupported_version_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    response = await _post_import(
        client,
        test_user_token,
        test_project,
        _payload(test_file.id, version=IMPORT_VERSION + 1),
    )

    assert response.status_code == 422


# ============== Reference integrity ==============

@pytest.mark.asyncio
async def test_local_import_dangling_file_reference_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    response = await _post_import(
        client,
        test_user_token,
        test_project,
        _payload(test_file.id + 999999),
    )

    assert response.status_code == 422


# ============== Configured limits ==============

@pytest.mark.asyncio
async def test_local_import_exceeding_gacha_limit_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    monkeypatch: pytest.MonkeyPatch,
):
    _set_import_limits(monkeypatch, gachas=1)
    payload = _payload(
        test_file.id,
        gachas=[
            _gacha(test_file.id, name="Gacha 1"),
            _gacha(test_file.id, name="Gacha 2"),
        ],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_local_import_exceeding_prize_limit_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    monkeypatch: pytest.MonkeyPatch,
):
    _set_import_limits(monkeypatch, prizes=1)
    payload = _payload(
        test_file.id,
        gachas=[
            _gacha(
                test_file.id,
                prizes=[
                    _prize(test_file.id, name="Prize 1"),
                    _prize(test_file.id, name="Prize 2"),
                ],
            )
        ],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_local_import_exceeding_listener_limit_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    monkeypatch: pytest.MonkeyPatch,
):
    _set_import_limits(monkeypatch, listeners=1)
    payload = _payload(
        test_file.id,
        listeners=[{"name": "Listener A"}, {"name": "Listener B"}],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422


# ============== Point and ceiling settings ==============

@pytest.mark.asyncio
async def test_local_import_prize_with_non_positive_weight_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    payload = _payload(
        test_file.id,
        gachas=[_gacha(test_file.id, prizes=[_prize(test_file.id, weight=0)])],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_local_import_pity_enabled_without_count_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    payload = _payload(
        test_file.id,
        gachas=[_gacha(test_file.id, pity_enabled=True, pity_count=None)],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_local_import_pity_enabled_with_zero_count_returns_422(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    payload = _payload(
        test_file.id,
        gachas=[_gacha(test_file.id, pity_enabled=True, pity_count=0)],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422


# ============== Atomicity ==============

@pytest.mark.asyncio
async def test_local_import_rejected_document_writes_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    gachas_before = await _count(db_session, GachaSet, GachaSet.project_id == test_project.id)
    listeners_before = await _count(db_session, Target, Target.project_id == test_project.id)

    payload = _payload(
        test_file.id,
        listeners=[{"name": "Listener A"}],
        gachas=[
            _gacha(test_file.id, name="Would Be Valid"),
            _gacha(test_file.id + 999999, name="Dangling Reference"),
        ],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code == 422
    assert await _count(
        db_session, GachaSet, GachaSet.project_id == test_project.id
    ) == gachas_before
    assert await _count(
        db_session, Target, Target.project_id == test_project.id
    ) == listeners_before


# ============== Valid imports must keep working ==============

@pytest.mark.asyncio
async def test_local_import_valid_document_persists_resolved_references(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
):
    payload = _payload(
        test_file.id,
        listeners=[{"name": "Imported Listener"}],
        gachas=[_gacha(test_file.id, name="Imported Gacha")],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code in (200, 201)

    gacha = (
        await db_session.execute(
            select(GachaSet).where(
                GachaSet.project_id == test_project.id,
                GachaSet.name == "Imported Gacha",
            )
        )
    ).scalar_one()
    prize = (
        await db_session.execute(
            select(GachaPrize).where(GachaPrize.gacha_set_id == gacha.id)
        )
    ).scalar_one()
    listener = (
        await db_session.execute(
            select(Target).where(
                Target.project_id == test_project.id,
                Target.name == "Imported Listener",
            )
        )
    ).scalar_one()

    assert prize.file_id == test_file.id
    assert listener.project_id == test_project.id


@pytest.mark.asyncio
async def test_local_import_valid_document_preserves_existing_project_data(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_gacha_set: GachaSet,
    test_file: File,
):
    payload = _payload(
        test_file.id,
        listeners=[{"name": "Imported Listener"}],
        gachas=[_gacha(test_file.id, name="Imported Gacha")],
    )

    response = await _post_import(client, test_user_token, test_project, payload)

    assert response.status_code in (200, 201)

    project = await db_session.get(Project, test_project.id)
    target = await db_session.get(Target, test_target.id)
    gacha_set = await db_session.get(GachaSet, test_gacha_set.id)

    assert project is not None
    assert project.name == test_project.name
    assert target is not None
    assert target.name == test_target.name
    assert gacha_set is not None
    assert gacha_set.name == test_gacha_set.name

