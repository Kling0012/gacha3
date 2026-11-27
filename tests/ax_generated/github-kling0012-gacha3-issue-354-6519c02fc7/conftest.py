import pytest


@pytest.fixture
def auth_headers():
    def headers(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    return headers
