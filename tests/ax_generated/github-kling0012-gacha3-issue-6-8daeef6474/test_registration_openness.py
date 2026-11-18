from app.config import settings


async def test_registration_status_returns_open_when_flag_is_true(client, monkeypatch):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.get("/api/auth/registration")

    assert response.status_code == 200
    assert response.json()["open"] is True
    assert response.json() == {"open": True}


async def test_registration_status_returns_closed_when_flag_is_false(client, monkeypatch):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", False)

    response = await client.get("/api/auth/registration")

    assert response.status_code == 200
    assert response.json()["open"] is False
    assert response.json() == {"open": False}


async def test_registration_status_returns_no_secret_or_count_fields(client, monkeypatch):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.get("/api/auth/registration")

    assert response.status_code == 200
    assert set(response.json()) == {"open"}


async def test_registration_status_rejects_post_method(client, monkeypatch):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post("/api/auth/registration")

    assert response.status_code == 405
