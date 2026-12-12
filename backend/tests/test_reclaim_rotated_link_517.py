"""リンクが新しくなった後に新しいリンクで登録し直すと、開けるリンクに戻る（#517）。"""
import pytest

from app.middleware.rate_limit import _fallback_store


@pytest.fixture(autouse=True)
def _clean_rate_limit():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


async def test_readd_after_rotate_uses_new_link(client, db_session, test_user_token, test_other_user_token, test_project, test_target):
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    owner = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid, old = test_project.id, test_target.id, test_target.dl_token
    assert (await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{old}"}, headers=viewer)).status_code == 201
    new = (await client.post(f"/api/projects/{pid}/targets/{tid}/rotate-token", headers=owner)).json()["dl_token"]
    assert (await client.get("/api/me/receive-links", headers=viewer)).json()[0]["status"] == "rotated"

    r = await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{new}"}, headers=viewer)
    assert r.status_code == 200, r.text
    rows = (await client.get("/api/me/receive-links", headers=viewer)).json()
    assert len(rows) == 1 and rows[0]["status"] == "ok" and rows[0]["dl_url"]


async def test_old_link_after_rotate_is_not_accepted(client, db_session, test_user_token, test_other_user_token, test_project, test_target):
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    owner = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid, old = test_project.id, test_target.id, test_target.dl_token
    await client.post(f"/api/projects/{pid}/targets/{tid}/rotate-token", headers=owner)
    r = await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{old}"}, headers=viewer)
    assert r.status_code == 404
