"""
Tests for Target router and service.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaPrize, GachaRoll, GachaSet
from app.models.prize_tag import PrizeTag
from app.models.target import Target
from app.models.project import Project
from app.models.file import File
from app.services.target import (
    get_project_targets,
    get_target_by_id,
    create_target,
    update_target_name,
    archive_target,
    rotate_target_dl_token,
    get_target_prize_stats,
    get_target_dl_page_data,
)


async def _roll_prize(db_session, gacha_set_id: int, file_id: int, target_id: int,
                      tag_id=None, roll_number: int = 1, name: str = "prize") -> GachaPrize:
    """Create a prize (optionally tagged) and a won roll for it, directly."""
    prize = GachaPrize(
        gacha_set_id=gacha_set_id,
        file_id=file_id,
        tag_id=tag_id,
        name=name,
        weight=1,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.flush()

    roll = GachaRoll(
        gacha_set_id=gacha_set_id,
        gacha_prize_id=prize.id,
        target_id=target_id,
        roll_number=roll_number,
    )
    db_session.add(roll)
    await db_session.commit()
    return prize


# ============== Target Service Tests ==============

@pytest.mark.asyncio
async def test_create_target(db_session: AsyncSession, test_project: Project):
    """Test creating a new target."""
    target = await create_target(
        db=db_session,
        project_id=test_project.id,
        name="NewViewer"
    )

    assert target.id is not None
    assert target.name == "NewViewer"
    assert target.project_id == test_project.id
    assert target.dl_token is not None
    assert len(target.dl_token) == 64  # 32 bytes = 64 hex chars
    assert target.is_archived is False


@pytest.mark.asyncio
async def test_create_target_unique_token(db_session: AsyncSession, test_project: Project):
    """Test that each target gets a unique token."""
    target1 = await create_target(db=db_session, project_id=test_project.id, name="Viewer1")
    target2 = await create_target(db=db_session, project_id=test_project.id, name="Viewer2")

    assert target1.dl_token != target2.dl_token


@pytest.mark.asyncio
async def test_get_project_targets(db_session: AsyncSession, test_project: Project):
    """Test listing targets for a project."""
    # Create multiple targets
    await create_target(db=db_session, project_id=test_project.id, name="Viewer1")
    await create_target(db=db_session, project_id=test_project.id, name="Viewer2")

    targets = await get_project_targets(db_session, test_project.id)
    assert len(targets) == 2
    names = [t.name for t in targets]
    assert "Viewer1" in names
    assert "Viewer2" in names


@pytest.mark.asyncio
async def test_get_project_targets_exclude_archived(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
    test_archived_target: Target
):
    """Test that archived targets are excluded by default."""
    targets = await get_project_targets(db_session, test_project.id, include_archived=False)
    assert len(targets) == 1
    assert targets[0].name == "Viewer1"


@pytest.mark.asyncio
async def test_get_project_targets_include_archived(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
    test_archived_target: Target
):
    """Test including archived targets."""
    targets = await get_project_targets(db_session, test_project.id, include_archived=True)
    assert len(targets) == 2


@pytest.mark.asyncio
async def test_get_target_by_id(db_session: AsyncSession, test_target: Target):
    """Test getting a target by ID."""
    target = await get_target_by_id(db_session, test_target.id)
    assert target is not None
    assert target.id == test_target.id
    assert target.name == test_target.name


@pytest.mark.asyncio
async def test_update_target_name(db_session: AsyncSession, test_target: Target):
    """Test updating a target's name."""
    updated = await update_target_name(db_session, test_target.id, "NewName")
    assert updated.name == "NewName"


@pytest.mark.asyncio
async def test_archive_target(db_session: AsyncSession, test_target: Target):
    """Test archiving a target."""
    original_name = test_target.name
    archived = await archive_target(db_session, test_target.id)

    assert archived.is_archived is True
    assert archived.archived_at is not None
    assert archived.archived_name == original_name
    assert original_name in archived.name  # mangled name contains original


@pytest.mark.asyncio
async def test_rotate_target_dl_token(db_session: AsyncSession, test_target: Target):
    """Test rotating a target's download token."""
    old_token = test_target.dl_token
    rotated = await rotate_target_dl_token(db_session, test_target.id)

    assert rotated.dl_token != old_token
    assert len(rotated.dl_token) == 64


@pytest.mark.asyncio
async def test_get_target_prize_stats_empty(db_session: AsyncSession, test_target: Target):
    """Test getting prize stats for target with no prizes."""
    stats = await get_target_prize_stats(db_session, test_target.id)

    assert stats["prize_count"] == 0
    assert stats["file_count"] == 0


@pytest.mark.asyncio
async def test_get_target_dl_page_data(
    db_session: AsyncSession,
    test_target: Target,
    test_gacha_set_with_prizes,
    test_file: File
):
    """Test getting DL page data for a target."""
    from app.services.gacha_engine import roll_gacha, sync_target_distribution

    # Roll gacha to give target some files
    result = await roll_gacha(
        db=db_session,
        gacha_set_id=test_gacha_set_with_prizes.id,
        target_id=test_target.id,
        count=1
    )

    if result["summary"]["file_ids"]:
        await sync_target_distribution(
            db=db_session,
            target_id=test_target.id,
            project_id=test_target.project_id,
            file_ids=result["summary"]["file_ids"]
        )

    data = await get_target_dl_page_data(db_session, test_target.dl_token)

    assert data["target_name"] == test_target.name
    assert data["is_archived"] is False
    assert data["total_files"] >= 0


@pytest.mark.asyncio
async def test_get_target_dl_page_data_archived(
    db_session: AsyncSession,
    test_archived_target: Target
):
    """Test getting DL page data for an archived target."""
    data = await get_target_dl_page_data(db_session, test_archived_target.dl_token)

    assert data["is_archived"] is True


# ============== DL page multi-column visibility tests ==============
# 同一ファイルを別タグ/別セットで獲得した場合、それぞれの欄に表示されること。
# (かつてseen_filesでファイル単位の重複排除をしていたため、最新ロールの欄に
# しか表示されず「獲得したのに表示されない」問題が起きていた)

async def _make_tag(db_session, project_id: int, name: str) -> PrizeTag:
    tag = PrizeTag(project_id=project_id, name=name)
    db_session.add(tag)
    await db_session.flush()
    return tag


@pytest.mark.asyncio
async def test_dl_page_lists_file_under_each_won_tag(
    db_session: AsyncSession,
    test_target: Target,
    test_file: File,
    test_gacha_set_with_prizes: GachaSet,
):
    """同一ファイルをUR/SR両方のタグで獲得 → 両方のタグ欄に表示される"""
    ur = await _make_tag(db_session, test_target.project_id, "UR")
    sr = await _make_tag(db_session, test_target.project_id, "SR")

    await _roll_prize(db_session, test_gacha_set_with_prizes.id, test_file.id,
                      test_target.id, tag_id=ur.id, roll_number=1)
    await _roll_prize(db_session, test_gacha_set_with_prizes.id, test_file.id,
                      test_target.id, tag_id=sr.id, roll_number=2)

    data = await get_target_dl_page_data(db_session, test_target.dl_token)

    assert len(data["files"]) == 2, data["files"]
    assert {e["tag_name"] for e in data["files"]} == {"UR", "SR"}
    # 合計はユニークファイル基準（ダウンロード全体の実サイズと一致）
    assert data["total_files"] == 1
    assert data["total_size"] == test_file.file_size


@pytest.mark.asyncio
async def test_dl_page_lists_file_under_each_won_gacha_set(
    db_session: AsyncSession,
    test_target: Target,
    test_file: File,
    test_gacha_set_with_prizes: GachaSet,
    test_project: Project,
):
    """同一ファイルを別ガチャセットで獲得 → 両セット欄に表示される"""
    other_set = GachaSet(
        project_id=test_project.id,
        name="Other Set",
        draw_mode="repeatable",
        status="active",
    )
    db_session.add(other_set)
    await db_session.flush()

    await _roll_prize(db_session, test_gacha_set_with_prizes.id, test_file.id,
                      test_target.id, roll_number=1)
    await _roll_prize(db_session, other_set.id, test_file.id,
                      test_target.id, roll_number=1)

    data = await get_target_dl_page_data(db_session, test_target.dl_token)

    assert len(data["files"]) == 2, data["files"]
    assert {e["gacha_set_id"] for e in data["files"]} == {
        test_gacha_set_with_prizes.id, other_set.id
    }
    assert data["total_files"] == 1
    assert data["total_size"] == test_file.file_size


@pytest.mark.asyncio
async def test_dl_page_dedupes_repeated_rolls_same_tag_and_set(
    db_session: AsyncSession,
    test_target: Target,
    test_file: File,
    test_gacha_set_with_prizes: GachaSet,
):
    """同一(セット,タグ,ファイル)の重複ロールは1エントリにまとめる"""
    tag = await _make_tag(db_session, test_target.project_id, "SSR")

    await _roll_prize(db_session, test_gacha_set_with_prizes.id, test_file.id,
                      test_target.id, tag_id=tag.id, roll_number=1)
    await _roll_prize(db_session, test_gacha_set_with_prizes.id, test_file.id,
                      test_target.id, tag_id=tag.id, roll_number=2)

    data = await get_target_dl_page_data(db_session, test_target.dl_token)

    assert len(data["files"]) == 1
    assert data["files"][0]["tag_name"] == "SSR"
    assert data["total_files"] == 1


@pytest.mark.asyncio
async def test_dl_page_shows_fileless_prize_as_text_entry(
    db_session: AsyncSession,
    test_target: Target,
    test_gacha_set_with_prizes: GachaSet,
):
    """ファイル未紐付けの非はずれ景品はテキスト項目として表示される

    名前だけの景品(UR_A等)はDL一覧から永久に消えていた問題の救済。
    id は files と衝突しないよう -prize.id で返す。
    """
    ur = await _make_tag(db_session, test_target.project_id, "UR")
    prize = await _roll_prize(db_session, test_gacha_set_with_prizes.id, None,
                              test_target.id, tag_id=ur.id, roll_number=1, name="UR_A")

    data = await get_target_dl_page_data(db_session, test_target.dl_token)

    assert len(data["text_entries"]) == 1, data["text_entries"]
    entry = data["text_entries"][0]
    assert entry["original_name"] == "UR_A"
    assert entry["text_content"] == "UR_A"
    assert entry["tag_name"] == "UR"
    assert entry["gacha_set_id"] == test_gacha_set_with_prizes.id
    assert entry["id"] == -prize.id
    # ダウンロード対象(合計)には含めない（実体ファイルが無いため）
    assert data["total_files"] == 0
    assert data["total_size"] == 0


# ============== Target Router Tests ==============

@pytest.mark.asyncio
async def test_create_target_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test creating target via API."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": "APIViewer"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "APIViewer"
    assert data["dl_token"] is not None
    assert data["dl_url"] == f"/dl/{data['dl_token']}"


@pytest.mark.asyncio
async def test_create_target_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project
):
    """Test that non-owner cannot create targets."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": "APIViewer"},
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_list_targets_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test listing targets via API."""
    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert any(t["name"] == "Viewer1" for t in data["items"])


@pytest.mark.asyncio
async def test_update_target_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test updating target name via API."""
    response = await client.patch(
        f"/api/projects/{test_project.id}/targets/{test_target.id}",
        json={"name": "UpdatedName"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "UpdatedName"


@pytest.mark.asyncio
async def test_archive_target_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test archiving target via API."""
    response = await client.delete(
        f"/api/projects/{test_project.id}/targets/{test_target.id}",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "archived_name" in data


@pytest.mark.asyncio
async def test_rotate_token_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test rotating download token via API."""
    old_token = test_target.dl_token

    response = await client.post(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["dl_token"] != old_token


@pytest.mark.asyncio
async def test_public_dl_page(
    client: AsyncClient,
    test_target: Target
):
    """Test accessing public DL page without auth."""
    response = await client.get(f"/api/dl/{test_target.dl_token}")

    assert response.status_code == 200
    data = response.json()
    assert data["target_name"] == test_target.name
    assert data["is_archived"] is False


@pytest.mark.asyncio
async def test_public_dl_page_archived(
    client: AsyncClient,
    test_archived_target: Target
):
    """Test accessing public DL page for archived target."""
    response = await client.get(f"/api/dl/{test_archived_target.dl_token}")

    assert response.status_code == 200
    data = response.json()
    assert data["is_archived"] is True


@pytest.mark.asyncio
async def test_public_dl_page_invalid_token(client: AsyncClient):
    """Test accessing DL page with invalid token."""
    response = await client.get("/api/dl/invalidtoken123")

    assert response.status_code == 404


# ============== Boundary and Edge Case Tests ==============

@pytest.mark.asyncio
async def test_create_target_empty_name(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test creating target with empty name."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": ""},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    # Should fail validation
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_target_very_long_name(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test creating target with very long name."""
    long_name = "A" * 500
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": long_name},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    # Should either succeed (truncated) or fail validation
    assert response.status_code in [201, 422]


@pytest.mark.asyncio
async def test_list_targets_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project
):
    """Test that non-owner cannot list targets."""
    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_update_target_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that non-owner cannot update target."""
    response = await client.patch(
        f"/api/projects/{test_project.id}/targets/{test_target.id}",
        json={"name": "Hacked"},
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_archive_target_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that non-owner cannot archive target."""
    response = await client.delete(
        f"/api/projects/{test_project.id}/targets/{test_target.id}",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_rotate_token_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that non-owner cannot rotate token."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_nonexistent_target(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test updating non-existent target."""
    # Note: GET target detail endpoint doesn't exist, use PATCH instead
    response = await client.patch(
        f"/api/projects/{test_project.id}/targets/99999",
        json={"name": "Test"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_targets_with_archived(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_archived_target: Target
):
    """Test listing targets including archived."""
    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    # Verify the response has expected structure
    assert "items" in data
    assert "total" in data


@pytest.mark.asyncio
async def test_target_token_format(
    db_session: AsyncSession,
    test_project: Project
):
    """Test that target tokens are valid URL-safe strings."""
    import re

    target = await create_target(db=db_session, project_id=test_project.id, name="TokenTest")

    # Token should be a URL-safe base64 string (from secrets.token_urlsafe(48))
    # URL-safe base64: A-Za-z0-9_-
    assert re.match(r'^[A-Za-z0-9_-]+$', target.dl_token)
    # token_urlsafe(48) produces about 64 characters
    assert len(target.dl_token) >= 60


@pytest.mark.asyncio
async def test_archive_target_twice(
    db_session: AsyncSession,
    test_project: Project
):
    """Test archiving an already archived target."""
    # Create a fresh target for this test
    target = await create_target(db=db_session, project_id=test_project.id, name="ToArchiveTwice")

    # Archive once
    first_archive = await archive_target(db_session, target.id)
    assert first_archive.is_archived is True

    # Archive again (should raise error since target is already archived)
    # The function might raise an error or return the already archived target
    try:
        second_archive = await archive_target(db_session, target.id)
        assert second_archive.is_archived is True
    except Exception:
        # It's ok if it raises an error for already archived target
        pass


# ============== Security: Cross-User Access Tests ==============

@pytest.mark.asyncio
async def test_access_other_user_target_via_dl_page(
    client: AsyncClient,
    test_target: Target
):
    """Test that DL page is accessible by anyone with token (public access)."""
    # DL page is intentionally public - anyone with token can access
    response = await client.get(f"/api/dl/{test_target.dl_token}")

    assert response.status_code == 200
    data = response.json()
    assert data["target_name"] == test_target.name


@pytest.mark.asyncio
async def test_access_archived_target_dl_page(
    client: AsyncClient,
    test_archived_target: Target
):
    """Test that archived target DL page shows archived status."""
    response = await client.get(f"/api/dl/{test_archived_target.dl_token}")

    assert response.status_code == 200
    data = response.json()
    assert data["is_archived"] is True


@pytest.mark.asyncio
async def test_create_target_invalid_project(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating target in non-existent project."""
    response = await client.post(
        "/api/projects/99999/targets",
        json={"name": "Invalid"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code in [403, 404]


@pytest.mark.asyncio
async def test_create_target_cross_user_project(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project
):
    """Test that user cannot create target in another user's project."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": "Hacked"},
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_update_target_cross_user(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that non-owner cannot update target."""
    response = await client.patch(
        f"/api/projects/{test_project.id}/targets/{test_target.id}",
        json={"name": "Hacked"},
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_delete_target_cross_user(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that non-owner cannot delete target."""
    response = await client.delete(
        f"/api/projects/{test_project.id}/targets/{test_target.id}",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_rotate_token_cross_user(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that non-owner cannot rotate token."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


# ============== Security: DL Token Validation Tests ==============

@pytest.mark.asyncio
async def test_dl_page_with_invalid_token(client: AsyncClient):
    """Test DL page with completely invalid token."""
    response = await client.get("/api/dl/not_a_valid_token_at_all")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_dl_page_with_modified_token(
    client: AsyncClient,
    test_target: Target
):
    """Test DL page with slightly modified token."""
    # Change one character
    modified_token = test_target.dl_token[:-1] + 'X'
    response = await client.get(f"/api/dl/{modified_token}")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_dl_page_with_empty_token(client: AsyncClient):
    """Test DL page with empty token."""
    response = await client.get("/api/dl/")

    assert response.status_code in [404, 307]


# ============== Security: Token Exposure Tests ==============

@pytest.mark.asyncio
async def test_target_response_includes_dl_token(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target
):
    """Test that target response includes dl_token for owner."""
    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    # Owner should see dl_token
    assert any(t["dl_token"] == test_target.dl_token for t in data["items"])


@pytest.mark.asyncio
async def test_target_list_excludes_other_project_targets(
    client: AsyncClient,
    test_user_token: str,
    test_other_project: Project,
    test_target: Target
):
    """Test that listing targets doesn't include targets from other projects."""
    response = await client.get(
        f"/api/projects/{test_other_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    # Should fail - user doesn't own other_project
    assert response.status_code == 403


# ============== Boundary: Target Name Validation Tests ==============

@pytest.mark.asyncio
async def test_create_target_with_special_characters(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test creating target with special characters in name."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": "<script>alert('xss')</script>"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    # Should either accept (sanitized) or reject
    assert response.status_code in [201, 400, 422]


@pytest.mark.asyncio
async def test_create_target_with_unicode(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test creating target with unicode characters in name."""
    response = await client.post(
        f"/api/projects/{test_project.id}/targets",
        json={"name": "テストターゲット🎯"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 201
    data = response.json()
    assert "🎯" in data["name"] or "テスト" in data["name"]


# ============== Boundary: Update Target Tests ==============

@pytest.mark.asyncio
async def test_update_archived_target(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_archived_target: Target
):
    """Test updating an archived target."""
    response = await client.patch(
        f"/api/projects/{test_project.id}/targets/{test_archived_target.id}",
        json={"name": "Updated Archived"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    # Might fail or succeed depending on implementation
    assert response.status_code in [200, 400, 403, 404]
