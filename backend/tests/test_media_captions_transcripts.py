"""音声・動画景品の WebVTT 字幕とテキスト文字起こし（WCAG 2.2 SC 1.2.1 / 1.2.2）のテスト。"""
from pathlib import Path
import pytest
from sqlalchemy import select

from app.config import settings
from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet
from app.models.target import Target

VALID_VTT = b"WEBVTT\n\n00:00:00.000 --> 00:00:02.500\n\xe3\x81\x93\xe3\x82\x93\xe3\x81\xab\xe3\x81\xa1\xe3\x81\xaf\n"
VALID_VTT_BOM = b"\xef\xbb\xbf" + VALID_VTT
MP4_BYTES = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"
MP3_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x00"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def _upload_media(client, token: str, filename: str, content_type: str, data: bytes, item_kind: str):
    s = await client.post(
        "/api/files/uploads",
        json={
            "filename": filename,
            "size": len(data),
            "content_type": content_type,
            "item_kind": item_kind,
        },
        headers=_auth(token),
    )
    assert s.status_code == 201, s.text
    uid = s.json()["upload_id"]
    put_r = await client.put(f"/api/uploads/{uid}/chunks/0", content=data, headers=_auth(token))
    assert put_r.status_code == 204
    done = await client.post(f"/api/uploads/{uid}/complete", headers=_auth(token))
    assert done.status_code == 201, done.text
    return done.json()


@pytest.mark.asyncio
async def test_vtt_rejected_as_standalone_prize_upload(client, test_project, test_user_token):
    assert "vtt" not in settings.ALLOWED_EXTENSIONS
    r = await client.post(
        f"/api/projects/{test_project.id}/files/upload",
        files={"file": ("sub.vtt", VALID_VTT, "text/vtt")},
        headers=_auth(test_user_token),
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_transcript_save_edit_clear_and_auth(client, test_project, test_user_token, test_other_user_token):
    voice = await _upload_media(client, test_user_token, "hello.mp3", "audio/mpeg", MP3_BYTES, "voice")
    assert voice["transcript"] is None
    assert voice["has_caption"] is False

    # Save via library route
    r = await client.patch(
        f"/api/files/{voice['id']}/transcript",
        json={"transcript": "こんにちは！\nいつも応援ありがとう。"},
        headers=_auth(test_user_token),
    )
    assert r.status_code == 200, r.text
    assert r.json()["transcript"] == "こんにちは！\nいつも応援ありがとう。"

    # Other user cannot update
    r_other = await client.patch(
        f"/api/files/{voice['id']}/transcript",
        json={"transcript": "乗っ取り"},
        headers=_auth(test_other_user_token),
    )
    assert r_other.status_code == 404

    # Project route can edit
    r_proj = await client.patch(
        f"/api/projects/{test_project.id}/files/{voice['id']}/transcript",
        json={"transcript": "編集後の文字起こし"},
        headers=_auth(test_user_token),
    )
    assert r_proj.status_code == 200
    assert r_proj.json()["transcript"] == "編集後の文字起こし"

    # Non-owner forbidden on project route
    r_forbid = await client.patch(
        f"/api/projects/{test_project.id}/files/{voice['id']}/transcript",
        json={"transcript": "NG"},
        headers=_auth(test_other_user_token),
    )
    assert r_forbid.status_code == 403

    # Clear with whitespace-only string
    r_clear = await client.patch(
        f"/api/files/{voice['id']}/transcript",
        json={"transcript": "   \n  "},
        headers=_auth(test_user_token),
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["transcript"] is None


@pytest.mark.asyncio
async def test_caption_upload_validation_replace_delete_and_file_cleanup(
    client, db_session, test_project, test_user_token
):
    video = await _upload_media(client, test_user_token, "clip.mp4", "video/mp4", MP4_BYTES, "video")
    fid = video["id"]

    # Reject wrong extension
    r_ext = await client.put(
        f"/api/files/{fid}/caption",
        files={"file": ("sub.srt", VALID_VTT, "text/plain")},
        headers=_auth(test_user_token),
    )
    assert r_ext.status_code == 400

    # Reject missing WEBVTT header
    r_hdr = await client.put(
        f"/api/files/{fid}/caption",
        files={"file": ("sub.vtt", b"00:00:00.000 --> 00:00:01.000\nhi\n", "text/vtt")},
        headers=_auth(test_user_token),
    )
    assert r_hdr.status_code == 400

    # Reject invalid UTF-8
    r_utf8 = await client.put(
        f"/api/files/{fid}/caption",
        files={"file": ("sub.vtt", b"WEBVTT\n\n\xff\xfe\xfd", "text/vtt")},
        headers=_auth(test_user_token),
    )
    assert r_utf8.status_code == 400

    # Reject > 1MB
    big_vtt = b"WEBVTT\n\n" + (b"a" * (1024 * 1024))
    r_big = await client.put(
        f"/api/files/{fid}/caption",
        files={"file": ("sub.vtt", big_vtt, "text/vtt")},
        headers=_auth(test_user_token),
    )
    assert r_big.status_code == 400

    # Upload valid VTT with BOM
    r_ok = await client.put(
        f"/api/files/{fid}/caption",
        files={"file": ("sub.vtt", VALID_VTT_BOM, "text/vtt")},
        headers=_auth(test_user_token),
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["has_caption"] is True
    assert r_ok.json()["caption_lang"] == "ja"

    row = (await db_session.execute(select(File).where(File.id == fid))).scalar_one()
    await db_session.refresh(row)
    first_caption_path = Path(row.caption_path)
    assert first_caption_path.exists()

    # Replace caption via project route -> old file removed
    r_rep = await client.put(
        f"/api/projects/{test_project.id}/files/{fid}/caption",
        files={"file": ("sub2.vtt", VALID_VTT, "text/vtt")},
        data={"caption_lang": "en"},
        headers=_auth(test_user_token),
    )
    assert r_rep.status_code == 200, r_rep.text
    assert r_rep.json()["has_caption"] is True
    assert r_rep.json()["caption_lang"] == "en"

    await db_session.refresh(row)
    second_caption_path = Path(row.caption_path)
    assert second_caption_path.exists()
    assert not first_caption_path.exists()

    # Delete caption -> file removed from disk
    r_del_cap = await client.delete(f"/api/files/{fid}/caption", headers=_auth(test_user_token))
    assert r_del_cap.status_code == 200
    assert r_del_cap.json()["has_caption"] is False
    assert not second_caption_path.exists()

    # Re-upload caption, then delete parent prize file -> both media and caption removed
    r_re = await client.put(
        f"/api/files/{fid}/caption",
        files={"file": ("sub3.vtt", VALID_VTT, "text/vtt")},
        headers=_auth(test_user_token),
    )
    assert r_re.status_code == 200
    await db_session.refresh(row)
    media_path = Path(row.file_path)
    third_caption_path = Path(row.caption_path)
    assert media_path.exists() and third_caption_path.exists()

    r_del_file = await client.delete(f"/api/files/{fid}", headers=_auth(test_user_token))
    assert r_del_file.status_code == 204
    assert not media_path.exists()
    assert not third_caption_path.exists()


@pytest.mark.asyncio
async def test_public_dl_page_and_caption_serving(
    client, db_session, test_project, test_user, test_user_token
):
    video = await _upload_media(client, test_user_token, "prize.mp4", "video/mp4", MP4_BYTES, "video")
    voice = await _upload_media(client, test_user_token, "voice.mp3", "audio/mpeg", MP3_BYTES, "voice")
    plain = await _upload_media(client, test_user_token, "plain.mp3", "audio/mpeg", MP3_BYTES, "voice")

    assert (
        await client.patch(
            f"/api/files/{video['id']}/transcript",
            json={"transcript": "動画の文字起こし"},
            headers=_auth(test_user_token),
        )
    ).status_code == 200
    assert (
        await client.put(
            f"/api/files/{video['id']}/caption",
            files={"file": ("prize.vtt", VALID_VTT, "text/vtt")},
            headers=_auth(test_user_token),
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/files/{voice['id']}/transcript",
            json={"transcript": "ボイスの文字起こし"},
            headers=_auth(test_user_token),
        )
    ).status_code == 200

    gset = GachaSet(project_id=test_project.id, name="メディアガチャ", status="active")
    db_session.add(gset)
    await db_session.flush()
    p_video = GachaPrize(gacha_set_id=gset.id, name="動画賞", weight=1, file_id=video["id"])
    p_plain = GachaPrize(gacha_set_id=gset.id, name="通常ボイス賞", weight=1, file_id=plain["id"])
    db_session.add_all([p_video, p_plain])
    await db_session.flush()

    target = Target(project_id=test_project.id, name="リスナーA", dl_token="tok_caption_test", common_files=[voice["id"]])
    other_target = Target(project_id=test_project.id, name="別リスナー", dl_token="tok_other_target")
    db_session.add_all([target, other_target])
    await db_session.flush()

    db_session.add_all([
        GachaRoll(gacha_set_id=gset.id, target_id=target.id, gacha_prize_id=p_video.id, roll_number=1),
        GachaRoll(gacha_set_id=gset.id, target_id=target.id, gacha_prize_id=p_plain.id, roll_number=2),
    ])
    await db_session.commit()

    # GET /api/dl/{dl_token} exposes transcript, has_caption, caption_lang
    dl = await client.get("/api/dl/tok_caption_test")
    assert dl.status_code == 200, dl.text
    body = dl.json()
    by_id = {f["id"]: f for f in body["files"]}
    assert by_id[video["id"]]["transcript"] == "動画の文字起こし"
    assert by_id[video["id"]]["has_caption"] is True
    assert by_id[video["id"]]["caption_lang"] == "ja"
    assert by_id[plain["id"]]["transcript"] is None
    assert by_id[plain["id"]]["has_caption"] is False

    common_by_id = {f["id"]: f for f in body["common_files"]}
    assert common_by_id[voice["id"]]["transcript"] == "ボイスの文字起こし"
    assert common_by_id[voice["id"]]["has_caption"] is False

    # GET /api/download/{dl_token}/file/{file_id}/caption returns text/vtt UTF-8
    cap = await client.get(f"/api/download/tok_caption_test/file/{video['id']}/caption")
    assert cap.status_code == 200, cap.text
    assert cap.headers["content-type"].startswith("text/vtt")
    assert "charset=utf-8" in cap.headers["content-type"].lower()
    assert cap.text.startswith("WEBVTT")

    # File without caption returns 404
    cap_none = await client.get(f"/api/download/tok_caption_test/file/{plain['id']}/caption")
    assert cap_none.status_code == 404

    # Other target who does not own the file gets 404
    cap_other = await client.get(f"/api/download/tok_other_target/file/{video['id']}/caption")
    assert cap_other.status_code == 404

    # Invalid token gets 404
    cap_bad = await client.get(f"/api/download/no_such_token/file/{video['id']}/caption")
    assert cap_bad.status_code == 404
