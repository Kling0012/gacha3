"""
使えない文字を含む受け取りトークンは、DB に届く前に 404 にする（#519）。

PostgreSQL（asyncpg）は NUL 文字（%00）を受け取ると
CharacterNotInRepertoireError を出し、500 になっていた。
トークンは secrets.token_urlsafe(48) なので [A-Za-z0-9_-] だけで足りる。
"""
import pytest

from app.services.download import get_target_by_dl_token
from app.services.target import get_target_by_token


class ExplodingSession:
    """DB に問い合わせが届いたら落ちるセッション。"""

    async def execute(self, *args, **kwargs):
        raise AssertionError("the token was sent to the database")


class _EmptyResult:
    def scalar_one_or_none(self):
        return None


class RecordingSession:
    """届いた問い合わせを数えるだけのセッション。"""

    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, *args, **kwargs):
        self.calls += 1
        return _EmptyResult()


UNSAFE_TOKENS = [
    "test\x00token",
    "\x00",
    "test%00token",
    "token with spaces",
    "abc\x01def",
    "x" * 65,  # dl_token は String(64)
]


@pytest.mark.parametrize("token", UNSAFE_TOKENS)
@pytest.mark.asyncio
async def test_download_helper_refuses_unsafe_token_before_the_database(token):
    assert await get_target_by_dl_token(ExplodingSession(), token) is None


@pytest.mark.parametrize("token", UNSAFE_TOKENS)
@pytest.mark.asyncio
async def test_target_helper_refuses_unsafe_token_before_the_database(token):
    assert await get_target_by_token(ExplodingSession(), token) is None


@pytest.mark.asyncio
async def test_a_real_token_still_reaches_the_database():
    """ふつうのトークンは今までどおり引く（守りで締め出さない）。"""
    token = "AbC-123_xyz" * 5  # 55 文字、token_urlsafe と同じ文字だけ
    session = RecordingSession()

    assert await get_target_by_dl_token(session, token) is None
    assert session.calls == 1
