async def test_health_database_is_ok_when_select_one_succeeds(client):
    response = await client.get("/api/health")

    assert response.json()["database"] == "ok"


async def test_health_executes_select_one_query(client, db_session, monkeypatch):
    executed_queries = []
    original_execute = db_session.execute

    async def execute_spy(statement, *args, **kwargs):
        executed_queries.append(str(statement))
        return await original_execute(statement, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", execute_spy, raising=False)

    response = await client.get("/api/health")

    assert executed_queries == ["SELECT 1"]


async def test_health_database_is_unavailable_when_select_one_raises(
    client,
    db_session,
    monkeypatch,
):
    async def raise_database_error(_statement, *args, **kwargs):
        raise RuntimeError("example-database-unavailable")

    monkeypatch.setattr(db_session, "execute", raise_database_error, raising=False)

    response = await client.get("/api/health")

    assert response.json()["database"] == "unavailable"


async def test_health_keeps_http_status_ok_when_database_raises(
    client,
    db_session,
    monkeypatch,
):
    async def raise_database_error(_statement, *args, **kwargs):
        raise RuntimeError("example-database-unavailable")

    monkeypatch.setattr(db_session, "execute", raise_database_error, raising=False)

    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["database"] == "unavailable"


async def test_health_keeps_existing_status_when_database_raises(
    client,
    db_session,
    monkeypatch,
):
    async def raise_database_error(_statement, *args, **kwargs):
        raise RuntimeError("example-database-unavailable")

    monkeypatch.setattr(db_session, "execute", raise_database_error, raising=False)

    response = await client.get("/api/health")

    assert response.json()["status"] == "healthy"
    assert response.json()["database"] == "unavailable"
