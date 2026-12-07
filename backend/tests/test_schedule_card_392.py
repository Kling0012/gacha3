"""#392 週間予定の画像の設定（/api/card-design の sched_*）。ロゴと自分の画像の扱いはカードと同じ線。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models.billing import DesignImage, Entitlement

URL = "/api/card-design"


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


def H(t):
    return {"Authorization": f"Bearer {t}"}


async def grant(db, user, tier):
    now = datetime.now(timezone.utc)
    row = Entitlement(user_id=user.id, tier=tier, source="admin", starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1))
    db.add(row)
    await db.commit()
    return row


async def image(db, user):
    row = DesignImage(user_id=user.id, path="/nonexistent/example.webp", bytes=1)
    db.add(row)
    await db.commit()
    return row.id


async def get(client, token):
    return (await client.get(URL, headers=H(token))).json()


async def put(client, token, body):
    return await client.put(URL, headers=H(token), json=body)


def sched(d):
    return {k: d[k] for k in ("sched_ratio", "sched_watermark_show", "sched_image_id", "sched_image_url")}


DEFAULTS = {"sched_ratio": "wide", "sched_watermark_show": True, "sched_image_id": None, "sched_image_url": None}


async def test_defaults(client, test_user_token, billing_on):
    assert sched(await get(client, test_user_token)) == DEFAULTS


async def test_free_ratio_is_remembered(client, test_user_token, billing_on):
    assert (await put(client, test_user_token, {"sched_ratio": "tall"})).status_code == 200
    assert (await get(client, test_user_token))["sched_ratio"] == "tall"


@pytest.mark.parametrize("tier", [0, 300])
async def test_below_500_cannot_hide_watermark(client, db_session, test_user, test_user_token, billing_on, tier):
    if tier:
        await grant(db_session, test_user, tier)
    assert (await put(client, test_user_token, {"sched_watermark_show": False})).status_code == 402


@pytest.mark.parametrize("tier", [0, 300])
async def test_below_500_cannot_use_own_image(client, db_session, test_user, test_user_token, billing_on, tier):
    if tier:
        await grant(db_session, test_user, tier)
    iid = await image(db_session, test_user)
    assert (await put(client, test_user_token, {"sched_image_id": iid})).status_code == 402


async def test_500_saves_own_image_without_watermark(client, db_session, test_user, test_user_token, billing_on):
    await grant(db_session, test_user, 500)
    iid = await image(db_session, test_user)
    want = {"sched_ratio": "square", "sched_watermark_show": False, "sched_image_id": iid,
            "sched_image_url": f"/api/design-images/{iid}/file"}
    r = await put(client, test_user_token, {"sched_ratio": "square", "sched_watermark_show": False, "sched_image_id": iid})
    assert r.status_code == 200, r.text
    assert sched(r.json()) == want == sched(await get(client, test_user_token))


async def test_others_or_missing_image_is_422(client, db_session, test_user, test_user_token, test_other_user, billing_on):
    await grant(db_session, test_user, 500)
    theirs = await image(db_session, test_other_user)
    for iid in (theirs, theirs + 100):
        assert (await put(client, test_user_token, {"sched_image_id": iid})).status_code == 422
    assert sched(await get(client, test_user_token)) == DEFAULTS


async def test_bad_ratio_is_422(client, test_user_token, billing_on):
    assert (await put(client, test_user_token, {"sched_ratio": "zzz"})).status_code == 422


async def test_lapsed_500_is_not_used_but_kept(client, db_session, test_user, test_user_token, billing_on):
    ent = await grant(db_session, test_user, 500)
    iid = await image(db_session, test_user)
    await put(client, test_user_token, {"sched_watermark_show": False, "sched_image_id": iid})
    ent.ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db_session.commit()
    assert sched(await get(client, test_user_token)) == DEFAULTS
    await grant(db_session, test_user, 500)
    back = await get(client, test_user_token)
    assert (back["sched_watermark_show"], back["sched_image_id"]) == (False, iid)


async def test_saving_card_without_sched_keys_keeps_them(client, db_session, test_user, test_user_token, billing_on):
    await grant(db_session, test_user, 500)
    iid = await image(db_session, test_user)
    await put(client, test_user_token, {"sched_ratio": "tall", "sched_watermark_show": False, "sched_image_id": iid})
    before = sched(await get(client, test_user_token))
    r = await put(client, test_user_token, {"template": "knight"})
    assert r.status_code == 200 and r.json()["template"] == "knight"
    assert sched(r.json()) == before and before["sched_image_id"] == iid


async def test_saving_sched_leaves_card_values(client, db_session, test_user, test_user_token, billing_on):
    await grant(db_session, test_user, 500)
    iid = await image(db_session, test_user)
    card = {"template": "ticket", "ratio": "tall", "dense": "C", "watermark_show": False, "watermark_text": "あおいの景品",
            "image_id": iid, "use_theme": False, "tags": ["IRIAM"]}
    await put(client, test_user_token, card)
    # 予定の画像の画面は sched_* だけを送る
    r = await put(client, test_user_token, {"sched_ratio": "square"})
    assert r.status_code == 200, r.text
    assert {k: r.json()[k] for k in card} == card and r.json()["sched_ratio"] == "square"


async def test_lapsed_saving_sched_only_keeps_card_values(client, db_session, test_user, test_user_token, billing_on):
    """プランが切れた人が予定の画像の縦横だけを選んでも、カードと予定の画像の 500 円の値は消えない。"""
    ent = await grant(db_session, test_user, 500)
    iid = await image(db_session, test_user)
    card = {"template": "ticket", "ratio": "tall", "dense": "C", "watermark_show": False, "watermark_text": "あおいの景品",
            "image_id": iid, "use_theme": False, "tags": ["IRIAM"]}
    await put(client, test_user_token, {**card, "sched_ratio": "square", "sched_watermark_show": False, "sched_image_id": iid})
    ent.ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db_session.commit()
    # 切れた人の GET は 500 円の値を伏せる。縦横を選ぶ保存は GET を読まず sched_ratio だけを送る
    r = await put(client, test_user_token, {"sched_ratio": "tall"})
    assert r.status_code == 200, r.text
    assert r.json()["sched_ratio"] == "tall"
    await grant(db_session, test_user, 500)
    back = await get(client, test_user_token)
    assert {k: back[k] for k in card} == card
    assert (back["sched_ratio"], back["sched_watermark_show"], back["sched_image_id"]) == ("tall", False, iid)


async def test_deleted_image_becomes_unselected(client, db_session, test_user, test_user_token, billing_on):
    await grant(db_session, test_user, 500)
    iid = await image(db_session, test_user)
    await put(client, test_user_token, {"sched_image_id": iid})
    assert (await client.delete(f"/api/design-images/{iid}", headers=H(test_user_token))).status_code == 204
    now = await get(client, test_user_token)
    assert (now["sched_image_id"], now["sched_image_url"]) == (None, None)
    assert (await put(client, test_user_token, now)).status_code == 200
