"""受け取りリンク登録（/api/me/receive-links）で /s/ の短縮コードを試す時の総当たり制限（#440）。

受け入れ: 間違った /s/ リンクを上限回数より多く送ると 429 になる。
境界: 正しい /s/ リンクは数えない・止めない。形の合わないコードは引かない。長い /dl/ リンクには掛けない。
失敗は /s/ の口と同じ数え方・同じ止め方を共有する。
"""
import pytest

from app.config import settings
from app.middleware import rate_limit

LIMIT = settings.SHORT_LINK_FAIL_LIMIT


@pytest.fixture(autouse=True)
def _memory_limiter(monkeypatch):
    """Redis には触れず、回数制限をこの試験のメモリだけで数える。"""
    async def no_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()
    yield
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _unknown_short_link(index: int) -> str:
    # 10 文字の英数字（PATTERN に合う）で、どの Target.short_code とも重ならない値
    return f"https://example.com/s/A{index:09d}"


async def _register(client, token, link):
    return await client.post("/api/me/receive-links", json={"link": link}, headers=_h(token))


async def _block_receive_link_failures(client, token) -> None:
    for i in range(LIMIT + 2):
        r = await _register(client, token, _unknown_short_link(i))
        if r.status_code == 429:
            return
    pytest.fail("受け取りリンクの失敗が上限に達しても 429 にならない")


async def test_receive_links_unknown_short_code_repeated_returns_429(
    client, test_user_token
):
    """間違った /s/ リンクを上限より多く送ると 429 で止まる。"""
    assert (await _register(client, test_user_token, _unknown_short_link(0))).status_code == 404
    statuses = [
        (await _register(client, test_user_token, _unknown_short_link(i))).status_code
        for i in range(1, LIMIT + 1)
    ]
    assert statuses[-1] == 429, statuses


async def test_receive_links_unknown_short_code_below_limit_returns_404(
    client, test_user_token
):
    """上限に届く前は 404 のままで、失敗は接続元ごとに数えられている。"""
    for i in range(max(LIMIT - 1, 1)):
        r = await _register(client, test_user_token, _unknown_short_link(i))
        assert r.status_code == 404, r.text
    assert rate_limit._short_fail_memory, "受け取りリンクの失敗が数えられていない"


async def test_receive_links_short_code_not_matching_pattern_is_not_resolved(
    client, db_session, test_user_token, test_target
):
    """PATTERN に合わない /s/ コードは、たとえ DB に同じ値があっても引かない。"""
    test_target.short_code = "badcode"
    await db_session.commit()
    r = await _register(client, test_user_token, "https://example.com/s/badcode")
    assert r.status_code == 404, r.text
    assert (await client.get("/api/me/receive-links", headers=_h(test_user_token))).json() == []


async def test_receive_links_correct_short_code_not_counted_as_failure(
    client, test_user_token, test_target
):
    """正しい /s/ リンクの登録は失敗の枠を 1 つも使わない。"""
    for i in range(max(LIMIT - 1, 1)):
        assert (await _register(client, test_user_token, _unknown_short_link(i))).status_code == 404
    assert (
        await _register(client, test_user_token, f"https://example.com/s/{test_target.short_code}")
    ).status_code in (200, 201)

    allowed_before_block = 0
    for i in range(3):
        r = await _register(client, test_user_token, _unknown_short_link(100 + i))
        if r.status_code == 429:
            break
        assert r.status_code == 404, r.text
        allowed_before_block += 1
    else:
        pytest.fail("受け取りリンクの失敗が上限に達しても 429 にならない")
    assert allowed_before_block == 1  # 正しい登録が 1 回分を消費していたら 0 になる


async def test_receive_links_correct_short_code_not_blocked_after_limit(
    client, test_user_token, test_target
):
    """失敗で止まった接続元からでも、正しい /s/ リンクは登録でき、一覧に dl_url が出る。"""
    await _block_receive_link_failures(client, test_user_token)
    r = await _register(
        client, test_user_token, f"https://example.com/s/{test_target.short_code}"
    )
    assert r.status_code in (200, 201), r.text
    rows = (await client.get("/api/me/receive-links", headers=_h(test_user_token))).json()
    row = next(x for x in rows if x["id"] == r.json()["id"])
    assert (row["status"], row["dl_url"]) == ("ok", f"/dl/{test_target.dl_token}")


async def test_receive_links_long_link_failure_not_blocked_by_short_link_limit(
    client, test_user_token
):
    """短縮コードの失敗で止まっている接続元でも、長い /dl/ リンクの失敗は 429 にしない。"""
    await _block_receive_link_failures(client, test_user_token)
    bad_token = "example-" + "a" * 56  # 64 文字。どの dl_token とも重ならない
    r = await _register(client, test_user_token, f"https://example.com/dl/{bad_token}")
    assert r.status_code == 404, r.text


async def test_receive_links_short_code_failures_share_block_with_short_links_route(
    client, test_user_token
):
    """登録の失敗で止まった接続元は、/s/ の口でも同じように 429 で止まる（守りを回り込ませない）。"""
    await _block_receive_link_failures(client, test_user_token)
    r = await client.get("/api/s/AAAAAAAAAA")
    assert r.status_code == 429, r.text
