"""
Tests for file endpoints.
"""
import pytest
import tempfile
import os
import shutil
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient
from unittest.mock import patch

from app.models.user import User
from app.models.project import Project
from app.models.file import File


async def create_file_record(
    db_session,
    *,
    project_id: int,
    uploaded_by: int,
    original_name: str,
    file_type: str = "file",
    text_content: str | None = None,
    file_size: int = 0,
    stock_quantity: int | None = None,
    created_at: datetime | None = None,
) -> File:
    file_record = File(
        project_id=project_id,
        filename=f"{original_name}.stored",
        original_name=original_name,
        file_path=f"/tmp/{original_name}",
        file_size=file_size,
        mime_type="text/plain" if file_type == "text" else "application/octet-stream",
        uploaded_by=uploaded_by,
        file_type=file_type,
        text_content=text_content,
        stock_quantity=stock_quantity,
        created_at=created_at,
    )
    db_session.add(file_record)
    await db_session.commit()
    await db_session.refresh(file_record)
    return file_record


class TestFileEndpoints:
    """Test file API endpoints."""

    @pytest.mark.asyncio
    async def test_upload_file_success(
        self,
        client: AsyncClient,
        test_project: Project,
        test_user_token: str
    ):
        """Test uploading a file as project owner."""
        temp_dir = tempfile.mkdtemp()
        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                # Create a test file
                test_content = b"Test file content"

                response = await client.post(
                    f"/api/projects/{test_project.id}/files/upload",
                    files={"file": ("test.pdf", test_content, "application/pdf")},
                    headers={"Authorization": f"Bearer {test_user_token}"},
                )

                assert response.status_code == 201
                data = response.json()
                assert data["original_name"] == "test.pdf"
                assert data["stock_quantity"] is None
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_file_with_stock(
        self,
        client: AsyncClient,
        test_project: Project,
        test_user_token: str
    ):
        """Test uploading a file with finite stock."""
        temp_dir = tempfile.mkdtemp()
        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                response = await client.post(
                    f"/api/projects/{test_project.id}/files/upload",
                    data={"stock_quantity": "5"},
                    files={"file": ("test.pdf", b"Test file content", "application/pdf")},
                    headers={"Authorization": f"Bearer {test_user_token}"},
                )

                assert response.status_code == 201
                data = response.json()
                assert data["stock_quantity"] == 5
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_file_not_owner(
        self,
        client: AsyncClient,
        test_project: Project,
        test_other_user_token: str
    ):
        """Test uploading a file as non-owner (should fail)."""
        test_content = b"Test file content"

        response = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("test.pdf", test_content, "application/pdf")},
            headers={"Authorization": f"Bearer {test_other_user_token}"},
        )

        assert response.status_code == 403
        assert "管理者権限" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_list_project_files(
        self,
        client: AsyncClient,
        test_project: Project,
        test_file: File,
        test_user_token: str
    ):
        """Test listing project files as owner."""
        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert data["page"] == 1
        assert data["page_size"] == 50
        assert "pages" in data
        assert "summary" in data
        assert data["summary"]["total_files"] >= 1
        assert any(f["id"] == test_file.id for f in data["items"])

    @pytest.mark.asyncio
    async def test_list_project_files_supports_search_and_filters(
        self,
        client: AsyncClient,
        db_session,
        test_project: Project,
        test_user: User,
        test_user_token: str
    ):
        """Test search and filter query params for file listing."""
        await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Alpha.pdf",
            file_type="file",
            file_size=1024,
            stock_quantity=None,
        )
        await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Beta link",
            file_type="text",
            text_content="https://example.com/special-download",
            stock_quantity=0,
        )
        await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Gamma.png",
            file_type="file",
            file_size=2048,
            stock_quantity=3,
        )

        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            params={"search": "special-download"},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["original_name"] == "Beta link"
        assert data["summary"]["total_files"] == 3
        assert data["summary"]["uploaded_file_count"] == 2
        assert data["summary"]["text_entry_count"] == 1
        assert data["summary"]["unlimited_stock_count"] == 1
        assert data["summary"]["out_of_stock_count"] == 1

        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            params={"file_type": "text", "stock_status": "out_of_stock"},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["file_type"] == "text"
        assert data["items"][0]["stock_quantity"] == 0

        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            params={"stock_status": "finite"},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["original_name"] == "Gamma.png"

    @pytest.mark.asyncio
    async def test_list_project_files_supports_sort_and_pagination(
        self,
        client: AsyncClient,
        db_session,
        test_project: Project,
        test_user: User,
        test_user_token: str
    ):
        """Test sorting and pagination query params for file listing."""
        base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
        await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Charlie.txt",
            file_size=500,
            stock_quantity=5,
            created_at=base_time,
        )
        await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Alpha.txt",
            file_size=200,
            stock_quantity=None,
            created_at=base_time + timedelta(minutes=1),
        )
        await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Bravo.txt",
            file_size=300,
            stock_quantity=0,
            created_at=base_time + timedelta(minutes=2),
        )

        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            params={"sort_by": "original_name", "sort_order": "asc", "page": 2, "page_size": 2},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert data["pages"] == 2
        assert data["page"] == 2
        assert data["page_size"] == 2
        assert len(data["items"]) == 1
        assert data["items"][0]["original_name"] == "Charlie.txt"

        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            params={"sort_by": "stock_quantity", "sort_order": "desc"},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert [item["original_name"] for item in data["items"]] == [
            "Alpha.txt",
            "Charlie.txt",
            "Bravo.txt",
        ]

    @pytest.mark.asyncio
    async def test_list_project_files_not_owner(
        self,
        client: AsyncClient,
        test_project: Project,
        test_other_user_token: str
    ):
        """Test listing files as non-owner (should fail)."""
        response = await client.get(
            f"/api/projects/{test_project.id}/files",
            headers={"Authorization": f"Bearer {test_other_user_token}"},
        )

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_create_text_entry_with_stock(
        self,
        client: AsyncClient,
        test_project: Project,
        test_user_token: str
    ):
        """Test creating a text entry with finite stock."""
        response = await client.post(
            f"/api/projects/{test_project.id}/files/text",
            json={
                "label": "Drive Link",
                "content": "https://example.com/file",
                "stock_quantity": 3,
            },
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["file_type"] == "text"
        assert data["stock_quantity"] == 3

    @pytest.mark.asyncio
    async def test_update_file_stock_success(
        self,
        client: AsyncClient,
        test_project: Project,
        test_file: File,
        test_user_token: str
    ):
        """Test updating file stock and resetting to unlimited."""
        response = await client.patch(
            f"/api/projects/{test_project.id}/files/{test_file.id}/stock",
            json={"stock_quantity": 0},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        assert response.json()["stock_quantity"] == 0

        response = await client.patch(
            f"/api/projects/{test_project.id}/files/{test_file.id}/stock",
            json={"stock_quantity": None},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        assert response.json()["stock_quantity"] is None

    @pytest.mark.asyncio
    async def test_delete_file_success(
        self,
        client: AsyncClient,
        db_session,
        test_project: Project,
        test_user: User,
        test_user_token: str
    ):
        """Test deleting a file as owner."""
        # Create a temp file
        temp_dir = tempfile.mkdtemp()
        temp_file_path = os.path.join(temp_dir, "test_delete.txt")
        with open(temp_file_path, "w") as f:
            f.write("test")

        file_record = File(
            project_id=test_project.id,
            filename="test_delete.txt",
            original_name="test_delete.txt",
            file_path=temp_file_path,
            file_size=4,
            mime_type="text/plain",
            uploaded_by=test_user.id
        )
        db_session.add(file_record)
        await db_session.commit()
        await db_session.refresh(file_record)

        try:
            response = await client.delete(
                f"/api/projects/{test_project.id}/files/{file_record.id}",
                headers={"Authorization": f"Bearer {test_user_token}"},
            )

            assert response.status_code == 204
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_delete_file_not_found(
        self,
        client: AsyncClient,
        test_project: Project,
        test_user_token: str
    ):
        """Test deleting a non-existent file."""
        response = await client.delete(
            f"/api/projects/{test_project.id}/files/9999",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 404
        assert "見つかりません" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_delete_file_not_owner(
        self,
        client: AsyncClient,
        test_project: Project,
        test_file: File,
        test_other_user_token: str
    ):
        """Test deleting a file as non-owner (should fail)."""
        response = await client.delete(
            f"/api/projects/{test_project.id}/files/{test_file.id}",
            headers={"Authorization": f"Bearer {test_other_user_token}"},
        )

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_list_project_files_exclude_ids_and_picker_flags(
        self,
        client: AsyncClient,
        db_session,
        test_project: Project,
        test_user: User,
        test_user_token: str,
    ):
        """Test exclude_ids, include_summary=false, and include_text_content=false."""
        f1 = await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="First.png",
            file_type="file",
            file_size=128,
        )
        f2 = await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Secret Link",
            file_type="text",
            text_content="https://example.com/needle-token-123",
        )
        f3 = await create_file_record(
            db_session,
            project_id=test_project.id,
            uploaded_by=test_user.id,
            original_name="Third.png",
            file_type="file",
            file_size=256,
        )
        project_id = test_project.id
        f1_id, f2_id, f3_id = f1.id, f2.id, f3.id
        db_session.expire_all()

        # exclude_ids filters rows and total; include_summary=false returns summary: null
        response = await client.get(
            f"/api/projects/{project_id}/files",
            params={
                "exclude_ids": f"{f1_id},{f3_id}",
                "include_summary": "false",
                "include_text_content": "false",
            },
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert [item["id"] for item in data["items"]] == [f2_id]
        assert data["summary"] is None
        assert data["items"][0]["text_content"] is None

        # include_text_content=false still matches search against File.text_content
        db_session.expire_all()
        search_resp = await client.get(
            f"/api/projects/{project_id}/files",
            params={
                "search": "needle-token-123",
                "include_summary": "false",
                "include_text_content": "false",
            },
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert search_resp.status_code == 200
        search_data = search_resp.json()
        assert search_data["total"] == 1
        assert search_data["items"][0]["id"] == f2_id
        assert search_data["items"][0]["text_content"] is None
        assert search_data["summary"] is None

        # /api/files mirrors the same flags
        db_session.expire_all()
        lib_resp = await client.get(
            "/api/files",
            params={
                "exclude_ids": str(f1_id),
                "search": "needle-token-123",
                "include_summary": "false",
                "include_text_content": "false",
            },
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert lib_resp.status_code == 200
        lib_data = lib_resp.json()
        assert lib_data["total"] == 1
        assert lib_data["items"][0]["id"] == f2_id
        assert lib_data["items"][0]["text_content"] is None
        assert lib_data["summary"] is None

        # Invalid exclude_ids returns 422
        bad_resp = await client.get(
            f"/api/projects/{project_id}/files",
            params={"exclude_ids": "1,abc"},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert bad_resp.status_code == 422
