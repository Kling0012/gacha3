"""メンバーごとの受け取りリンク（/dl/all/{token}）の作り直しとアーカイブ（#498）。

作り直しの入口は POST /api/listeners/{lid}/rotate-token とする。
"""
import pytest

from app.middleware import rate_limit


@pytest.fixture(autouse=True)
def _isolate_short_link_limiter(monkeypatch):
    async def no_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()
    yield
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_project(client, headers, name="8月"):
    response = await client.post("/api/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _create_member(client, headers, project_id, name):
    response = await client.post(f"/api/projects/{project_id}/targets", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    target = response.json()
    detail = await client.get(f"/api/listeners/{target['listener_id']}", headers=headers)
    assert detail.status_code == 200, detail.text
    return target, detail.json()


def _dl_token(dl_url: str) -> str:
    return dl_url.rsplit("/dl/all/", 1)[1]


def _short_code(share_url: str) -> str:
    return share_url.rsplit("/s/", 1)[1]


async def test_rotated_member_link_old_token_returns_404(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, detail = await _create_member(client, headers, project_id, "ゆき")
    old_token = _dl_token(detail["dl_url"])

    response = await client.post(f"/api/listeners/{target['listener_id']}/rotate-token", headers=headers)

    assert response.status_code == 200, response.text
    assert (await client.get(f"/api/dl-all/{old_token}")).status_code == 404


async def test_rotated_member_link_new_token_works(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, before = await _create_member(client, headers, project_id, "ゆき")
    old_token = _dl_token(before["dl_url"])

    response = await client.post(f"/api/listeners/{target['listener_id']}/rotate-token", headers=headers)

    assert response.status_code == 200, response.text
    after = (await client.get(f"/api/listeners/{target['listener_id']}", headers=headers)).json()
    new_token = _dl_token(after["dl_url"])
    assert new_token != old_token
    page = await client.get(f"/api/dl-all/{new_token}")
    assert page.status_code == 200, page.text
    assert [link["dl_url"] for link in page.json()["links"]] == [f"/dl/{target['dl_token']}"]


async def test_rotated_member_link_old_short_code_returns_404(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, detail = await _create_member(client, headers, project_id, "ゆき")
    old_code = _short_code(detail["share_url"])

    response = await client.post(f"/api/listeners/{target['listener_id']}/rotate-token", headers=headers)

    assert response.status_code == 200, response.text
    assert (await client.get(f"/api/s/{old_code}")).status_code == 404


async def test_rotated_member_link_new_short_code_resolves_to_new_token(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, before = await _create_member(client, headers, project_id, "ゆき")
    old_code = _short_code(before["share_url"])

    response = await client.post(f"/api/listeners/{target['listener_id']}/rotate-token", headers=headers)

    assert response.status_code == 200, response.text
    after = (await client.get(f"/api/listeners/{target['listener_id']}", headers=headers)).json()
    new_code = _short_code(after["share_url"])
    assert new_code != old_code
    resolved = await client.get(f"/api/s/{new_code}")
    assert resolved.status_code == 200, resolved.text
    assert resolved.json() == {"to": f"/dl/all/{_dl_token(after['dl_url'])}"}


async def test_archived_member_link_returns_404(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, detail = await _create_member(client, headers, project_id, "ゆき")
    token = _dl_token(detail["dl_url"])

    response = await client.post(f"/api/listeners/{target['listener_id']}/archive", headers=headers)

    assert response.status_code == 200, response.text
    rows = (await client.get(f"/api/projects/{project_id}/targets", headers=headers)).json()["items"]
    assert next(row for row in rows if row["id"] == target["id"])["is_archived"] is False
    assert (await client.get(f"/api/dl-all/{token}")).status_code == 404


async def test_bulk_archived_member_link_returns_404(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, detail = await _create_member(client, headers, project_id, "ゆき")
    token = _dl_token(detail["dl_url"])

    response = await client.post("/api/listeners/bulk-archive", json={"ids": [target["listener_id"]]}, headers=headers)

    assert response.status_code == 200, response.text
    assert (await client.get(f"/api/dl-all/{token}")).status_code == 404


async def test_unrotated_member_link_keeps_working(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    rotated, _ = await _create_member(client, headers, project_id, "ゆき")
    kept, before = await _create_member(client, headers, project_id, "そら")
    kept_token = _dl_token(before["dl_url"])

    response = await client.post(f"/api/listeners/{rotated['listener_id']}/rotate-token", headers=headers)

    assert response.status_code == 200, response.text
    after = (await client.get(f"/api/listeners/{kept['listener_id']}", headers=headers)).json()
    assert after["dl_url"] == before["dl_url"]
    assert after["share_url"] == before["share_url"]
    page = await client.get(f"/api/dl-all/{kept_token}")
    assert page.status_code == 200, page.text
    assert [link["dl_url"] for link in page.json()["links"]] == [f"/dl/{kept['dl_token']}"]


async def test_rotated_member_link_cannot_be_rotated_by_other_user(client, test_user_token, test_other_user_token):
    owner = _auth(test_user_token)
    other = _auth(test_other_user_token)
    project_id = await _create_project(client, owner)
    target, _ = await _create_member(client, owner, project_id, "ゆき")
    listener_id = target["listener_id"]
    assert (await client.post(f"/api/listeners/{listener_id}/rotate-token", headers=owner)).status_code == 200
    current = (await client.get(f"/api/listeners/{listener_id}", headers=owner)).json()["dl_url"]

    response = await client.post(f"/api/listeners/{listener_id}/rotate-token", headers=other)

    assert response.status_code == 404
    after = (await client.get(f"/api/listeners/{listener_id}", headers=owner)).json()
    assert after["dl_url"] == current
    assert (await client.get(f"/api/dl-all/{_dl_token(current)}")).status_code == 200


async def test_rotated_member_link_keeps_participation_links(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, _ = await _create_member(client, headers, project_id, "ゆき")

    response = await client.post(f"/api/listeners/{target['listener_id']}/rotate-token", headers=headers)

    assert response.status_code == 200, response.text
    rows = (await client.get(f"/api/projects/{project_id}/targets", headers=headers)).json()["items"]
    row = next(item for item in rows if item["id"] == target["id"])
    assert row["dl_token"] == target["dl_token"]
    assert row["share_url"] == target["share_url"]


async def test_archived_member_link_cannot_be_rotated(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, _ = await _create_member(client, headers, project_id, "ゆき")
    lid = target["listener_id"]
    assert (await client.post(f"/api/listeners/{lid}/archive", headers=headers)).status_code == 200

    response = await client.post(f"/api/listeners/{lid}/rotate-token", headers=headers)

    assert response.status_code == 400, response.text


async def test_archived_member_short_code_returns_404(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, detail = await _create_member(client, headers, project_id, "ゆき")
    code = _short_code(detail["share_url"])
    assert (await client.get(f"/api/s/{code}")).status_code == 200

    response = await client.post(f"/api/listeners/{target['listener_id']}/archive", headers=headers)

    assert response.status_code == 200, response.text
    assert (await client.get(f"/api/s/{code}")).status_code == 404


async def test_restored_member_link_is_the_same_and_works_again(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, before = await _create_member(client, headers, project_id, "ゆき")
    lid = target["listener_id"]
    assert (await client.post(f"/api/listeners/{lid}/archive", headers=headers)).status_code == 200
    archived = (await client.get(f"/api/listeners/{lid}", headers=headers)).json()
    assert (archived["dl_url"], archived["share_url"]) == (None, None)

    response = await client.post(f"/api/listeners/{lid}/restore", headers=headers)

    assert response.status_code == 200, response.text
    after = (await client.get(f"/api/listeners/{lid}", headers=headers)).json()
    assert (after["dl_url"], after["share_url"]) == (before["dl_url"], before["share_url"])
    assert (await client.get(f"/api/dl-all/{_dl_token(before['dl_url'])}")).status_code == 200
    assert (await client.get(f"/api/s/{_short_code(before['share_url'])}")).status_code == 200


async def test_rotated_event_link_response_keeps_listener_id(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, _ = await _create_member(client, headers, project_id, "ゆき")

    response = await client.post(
        f"/api/projects/{project_id}/targets/{target['id']}/rotate-token", headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["listener_id"] == target["listener_id"]


async def test_renamed_target_response_keeps_listener_id(client, test_user_token):
    headers = _auth(test_user_token)
    project_id = await _create_project(client, headers)
    target, _ = await _create_member(client, headers, project_id, "ゆき")

    response = await client.patch(
        f"/api/projects/{project_id}/targets/{target['id']}",
        json={"name": "あき"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["listener_id"] == target["listener_id"]
