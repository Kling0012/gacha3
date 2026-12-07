"""受け取りページの再生（#386）と端末の所持一覧の重なりの判定（#388）。"""
import pytest

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.models.file import File

DATA = bytes(range(100))


@pytest.fixture(autouse=True)
def clean_rate_limit():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


@pytest.fixture
async def media_url(client, db_session, tmp_path, test_user_token, test_user, test_project, test_target):
    path = tmp_path / "voice.mp3"
    path.write_bytes(DATA)
    f = File(owner_id=test_user.id, project_id=test_project.id, filename="voice.mp3", original_name="voice.mp3",
             file_path=str(path), file_size=len(DATA), mime_type="audio/mpeg", uploaded_by=test_user.id, file_type="file")
    db_session.add(f)
    await db_session.commit()
    r = await client.post(f"/api/projects/{test_project.id}/targets/{test_target.id}/common-files",
                          json={"file_id": f.id}, headers={"Authorization": f"Bearer {test_user_token}"})
    assert r.status_code == 200, r.text
    return f"/api/download/{test_target.dl_token}/file/{f.id}"


async def test_single_file_answers_range_with_206(client, media_url):
    r = await client.get(media_url, headers={"Range": "bytes=10-19"})
    assert r.status_code == 206
    assert r.content == DATA[10:20]
    assert r.headers["content-range"] == "bytes 10-19/100"
    assert r.headers["content-type"] == "audio/mpeg"


async def test_single_file_range_out_of_bounds_is_416(client, media_url):
    r = await client.get(media_url, headers={"Range": "bytes=500-600"})
    assert r.status_code == 416
    assert r.headers["content-range"] == "bytes */100"


async def test_range_requests_do_not_use_up_the_download_limit(client, media_url, monkeypatch):
    monkeypatch.setattr(settings, "DOWNLOAD_RATE_LIMIT_PER_MINUTE", 3)
    for _ in range(10):
        assert (await client.get(media_url, headers={"Range": "bytes=0-9"})).status_code == 206
    assert (await client.get(media_url)).status_code == 200


async def test_range_requests_still_have_a_limit(client, media_url, monkeypatch):
    monkeypatch.setattr(settings, "DOWNLOAD_RANGE_RATE_LIMIT_PER_MINUTE", 2)
    codes = [(await client.get(media_url, headers={"Range": "bytes=0-9"})).status_code for _ in range(3)]
    assert codes == [206, 206, 429]


async def test_plain_downloads_keep_their_limit(client, media_url, monkeypatch):
    monkeypatch.setattr(settings, "DOWNLOAD_RATE_LIMIT_PER_MINUTE", 2)
    codes = [(await client.get(media_url)).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.parametrize("kind", ["voice", "video"])
async def test_owner_can_set_voice_and_video_kind(client, test_project, test_file, test_user_token, kind):
    r = await client.patch(f"/api/projects/{test_project.id}/files/{test_file.id}/kind", json={"item_kind": kind},
                           headers={"Authorization": f"Bearer {test_user_token}"})
    assert r.status_code == 200 and r.json()["item_kind"] == kind


async def test_my_links_return_the_registered_token_even_when_rotated(client, db_session, test_other_user_token, test_target):
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    old = test_target.dl_token
    r = await client.post("/api/me/receive-links", json={"link": f"https://example.com/dl/{old}"}, headers=viewer)
    assert r.status_code == 201, r.text
    assert (await client.get("/api/me/receive-links", headers=viewer)).json()[0]["token"] == old
    test_target.dl_token = "example-new-token"
    await db_session.commit()
    row = (await client.get("/api/me/receive-links", headers=viewer)).json()[0]
    # 端末の記録と重ねないための値。新しいトークンは渡さない
    assert row["status"] == "rotated" and row["token"] == old and row["dl_url"] is None
    assert "example-new-token" not in str(row)


async def test_single_file_releases_the_db_connection_before_streaming(client, db_session, media_url):
    # 依存の後始末は本文を送り終えた後。再生中ずっと接続を持つと、人数分の枠が塞がる
    r = await client.get(media_url, headers={"Range": "bytes=0-9"})
    assert r.status_code == 206
    assert not db_session.in_transaction()
