"""
Pytest configuration and fixtures for testing.
"""
import os

# admin_main.py は管理者資格情報のフォールバックを持たないため、
# モジュール import より前にテスト用の値を明示設定する
os.environ.setdefault("ADMIN_USERNAME", "test-admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")

import pytest
import asyncio
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator, Generator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import select

from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.models.file import File
from app.models.gacha import GachaSet, GachaPrize, GachaRoll, GachaSetStatus, DrawMode
from app.models.distribution import Distribution
from app.models.invitation import InvitationToken
from app.utils.security import hash_password, create_access_token


# Test database URL (in-memory SQLite for testing)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest.fixture(scope="function")
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session


@pytest.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client."""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def admin_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client for the admin API (Basic-auth, internal app)."""
    from app.admin_main import (
        app as admin_app,
        verify_admin_credentials,
        ADMIN_USERNAME,
        ADMIN_PASSWORD,
    )

    async def override_get_db():
        yield db_session

    admin_app.dependency_overrides[get_db] = override_get_db
    # Reset Basic-auth rate-limit state so tests are not throttled by prior runs.
    verify_admin_credentials._attempts.clear()
    transport = ASGITransport(app=admin_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        auth=(ADMIN_USERNAME, ADMIN_PASSWORD),
    ) as ac:
        yield ac

    admin_app.dependency_overrides.clear()


# ============== User Fixtures ==============

@pytest.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user (project owner)."""
    user = User(
        email="test@example.com",
        password_hash=hash_password("password123"),
        username="testuser",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def test_user_token(test_user: User, db_session: AsyncSession) -> str:
    """Generate auth token for test user."""
    await db_session.refresh(test_user)
    return create_access_token({"sub": test_user.id})


@pytest.fixture
async def test_other_user(db_session: AsyncSession) -> User:
    """Create another test user (not owner)."""
    user = User(
        email="other@example.com",
        password_hash=hash_password("password123"),
        username="otheruser",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def test_other_user_token(test_other_user: User, db_session: AsyncSession) -> str:
    """Generate auth token for other test user."""
    await db_session.refresh(test_other_user)
    return create_access_token({"sub": test_other_user.id})


@pytest.fixture
async def super_admin_user(db_session: AsyncSession) -> User:
    """Create a super admin user (admin invitations use the first super_admin as creator)."""
    user = User(
        email="superadmin@example.com",
        password_hash=hash_password("password123"),
        username="superadmin",
        is_active=True,
        site_role="super_admin",
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def super_admin_token(super_admin_user: User, db_session: AsyncSession) -> str:
    """Generate auth token for super admin user (cookie-auth admin invitation tests)."""
    await db_session.refresh(super_admin_user)
    return create_access_token({"sub": super_admin_user.id})


# ============== Project Fixtures ==============

@pytest.fixture
async def test_project(db_session: AsyncSession, test_user: User) -> Project:
    """Create a test project owned by test_user."""
    project = Project(
        name="Test Project",
        description="A test project",
        is_public=True,
        allow_search=True,
        created_by=test_user.id,
        status=ProjectStatus.ACTIVE.value,
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


@pytest.fixture
async def test_other_project(db_session: AsyncSession, test_other_user: User) -> Project:
    """Create another test project owned by other_user."""
    project = Project(
        name="Other Project",
        description="Another test project",
        is_public=True,
        allow_search=True,
        created_by=test_other_user.id,
        status=ProjectStatus.ACTIVE.value,
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


# ============== Target Fixtures ==============

@pytest.fixture
async def test_target(db_session: AsyncSession, test_project: Project) -> Target:
    """Create a test target (viewer)."""
    import secrets
    target = Target(
        project_id=test_project.id,
        name="Viewer1",
        dl_token=secrets.token_hex(32),
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()
    await db_session.refresh(target)
    return target


@pytest.fixture
async def test_target2(db_session: AsyncSession, test_project: Project) -> Target:
    """Create a second test target."""
    import secrets
    target = Target(
        project_id=test_project.id,
        name="Viewer2",
        dl_token=secrets.token_hex(32),
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()
    await db_session.refresh(target)
    return target


@pytest.fixture
async def test_archived_target(db_session: AsyncSession, test_project: Project) -> Target:
    """Create an archived test target."""
    import secrets
    from datetime import datetime, timezone
    target = Target(
        project_id=test_project.id,
        name="ArchivedViewer",
        dl_token=secrets.token_hex(32),
        is_archived=True,
        archived_at=datetime.now(timezone.utc),
        archived_name="ArchivedViewer_123",
    )
    db_session.add(target)
    await db_session.commit()
    await db_session.refresh(target)
    return target


# ============== File Fixtures ==============

@pytest.fixture
async def test_file(db_session: AsyncSession, test_project: Project, test_user: User) -> File:
    """Create a test file record."""
    file = File(
        project_id=test_project.id,
        filename="test_file.pdf",
        original_name="test.pdf",
        file_path="/tmp/test.pdf",
        file_size=1024,
        mime_type="application/pdf",
        uploaded_by=test_user.id,
    )
    db_session.add(file)
    await db_session.commit()
    await db_session.refresh(file)
    return file


@pytest.fixture
async def test_file2(db_session: AsyncSession, test_project: Project, test_user: User) -> File:
    """Create a second test file record."""
    file = File(
        project_id=test_project.id,
        filename="test_file2.png",
        original_name="image.png",
        file_path="/tmp/image.png",
        file_size=2048,
        mime_type="image/png",
        uploaded_by=test_user.id,
    )
    db_session.add(file)
    await db_session.commit()
    await db_session.refresh(file)
    return file


# ============== Gacha Fixtures ==============

@pytest.fixture
async def test_gacha_set(db_session: AsyncSession, test_project: Project) -> GachaSet:
    """Create a test gacha set (repeatable mode)."""
    gacha_set = GachaSet(
        project_id=test_project.id,
        name="Test Gacha Set",
        description="A test gacha set",
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.DRAFT.value,
    )
    db_session.add(gacha_set)
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


@pytest.fixture
async def test_exhaustible_gacha_set(db_session: AsyncSession, test_project: Project) -> GachaSet:
    """Create a test exhaustible gacha set."""
    gacha_set = GachaSet(
        project_id=test_project.id,
        name="Exhaustible Gacha Set",
        description="An exhaustible gacha set",
        draw_mode=DrawMode.EXHAUSTIBLE.value,
        status=GachaSetStatus.DRAFT.value,
    )
    db_session.add(gacha_set)
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


@pytest.fixture
async def test_gacha_set_with_prizes(
    db_session: AsyncSession,
    test_project: Project,
    test_file: File
) -> GachaSet:
    """Create a test gacha set with prizes loaded."""
    gacha_set = GachaSet(
        project_id=test_project.id,
        name="Test Gacha Set",
        description="A test gacha set",
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    # Add a prize
    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=test_file.id,
        name="Test Prize",
        description="A test prize",
        weight=10,
        is_lose=False,
    )
    db_session.add(prize)

    # Add a lose prize
    lose_prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=None,
        name="Lose",
        description="Better luck next time",
        weight=90,
        is_lose=True,
        lose_message="残念！次回に期待！",
    )
    db_session.add(lose_prize)

    await db_session.commit()
    await db_session.refresh(gacha_set)

    # Reload with prizes
    result = await db_session.execute(
        select(GachaSet).where(GachaSet.id == gacha_set.id)
    )
    gacha_set = result.scalar_one()
    return gacha_set


@pytest.fixture
async def test_exhaustible_gacha_set_with_prizes(
    db_session: AsyncSession,
    test_project: Project,
    test_file: File,
    test_file2: File
) -> GachaSet:
    """Create an exhaustible gacha set with multiple prizes."""
    gacha_set = GachaSet(
        project_id=test_project.id,
        name="Exhaustible Gacha Set",
        description="An exhaustible gacha set",
        draw_mode=DrawMode.EXHAUSTIBLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    # Add prizes
    prize1 = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=test_file.id,
        name="Prize 1",
        description="First prize",
        weight=1,
        is_lose=False,
    )
    db_session.add(prize1)

    prize2 = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=test_file2.id,
        name="Prize 2",
        description="Second prize",
        weight=1,
        is_lose=False,
    )
    db_session.add(prize2)

    await db_session.commit()
    await db_session.refresh(gacha_set)

    # Reload with prizes
    result = await db_session.execute(
        select(GachaSet).where(GachaSet.id == gacha_set.id)
    )
    gacha_set = result.scalar_one()
    return gacha_set


@pytest.fixture
async def test_gacha_prize(
    db_session: AsyncSession,
    test_gacha_set: GachaSet,
    test_file: File
) -> GachaPrize:
    """Create a test gacha prize."""
    prize = GachaPrize(
        gacha_set_id=test_gacha_set.id,
        file_id=test_file.id,
        name="Test Prize",
        description="A test prize",
        weight=10,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(prize)
    return prize


@pytest.fixture
async def test_lose_prize(db_session: AsyncSession, test_gacha_set: GachaSet) -> GachaPrize:
    """Create a test lose prize."""
    prize = GachaPrize(
        gacha_set_id=test_gacha_set.id,
        file_id=None,
        name="Lose",
        description="Better luck next time",
        weight=90,
        is_lose=True,
        lose_message="残念！次回に期待！",
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(prize)
    return prize


# ============== Distribution Fixtures ==============

@pytest.fixture
async def test_distribution(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
    test_file: File
) -> Distribution:
    """Create a test distribution."""
    distribution = Distribution(
        project_id=test_project.id,
        target_id=test_target.id,
        file_ids=[test_file.id],
        is_downloaded=False,
    )
    db_session.add(distribution)
    await db_session.commit()
    await db_session.refresh(distribution)
    return distribution


# ============== Invitation Token Fixtures ==============

@pytest.fixture
async def invite_token(db_session: AsyncSession, test_user: User) -> str:
    """Create a valid invitation token for use in registration tests."""
    token = InvitationToken(
        site_role="normal",
        created_by=test_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        invite_email="newuser@example.com",
    )
    db_session.add(token)
    await db_session.commit()
    await db_session.refresh(token)
    return token.token


@pytest.fixture
async def invite_token_no_email(db_session: AsyncSession, test_user: User) -> str:
    """Create a valid invitation token WITHOUT email for URL-only registration tests."""
    token = InvitationToken(
        site_role="normal",
        created_by=test_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        invite_email=None,
    )
    db_session.add(token)
    await db_session.commit()
    await db_session.refresh(token)
    return token.token


@pytest.fixture
async def invite_token_with_existing_email(db_session: AsyncSession, test_user: User) -> str:
    """Create an invitation token pointing to an already-registered email."""
    token = InvitationToken(
        site_role="normal",
        created_by=test_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        invite_email=test_user.email,
    )
    db_session.add(token)
    await db_session.commit()
    await db_session.refresh(token)
    return token.token
