"""issue #448: ガチャの試し引き（/test-roll）の 1 回の count に上限を付ける。

受け入れの例:
- 決めた上限を超える count は 422。
- 1 万回の引きは今まで通り引ける。

上限の具体的な値（10 万〜100 万など）は製品の決定待ちなので、値に依存しない。
どの妥当な上限よりも確実に大きい 10 億を「上限を超える count」として使い、
10,000 を「今まで通り引ける count」として使う。

10 億をそのまま今のコードに流すと、抽選の一覧を 10 億個つくろうとしてメモリを尽くす。
そのため抽選（weighted_random_select_many）を差し替え、呼ばれたら記録して失敗させる。
こうすると巨大 count が抽選まで届いていないことを、実際に大量のメモリを使わずに確かめられる。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaPrize, GachaSet, GachaSetStatus


# 製品の決定待ちの上限（例: 10 万〜100 万）より確実に大きい値
OVER_CAP = 1_000_000_000
# 受け入れ条件「1 万回の引きは今まで通り引ける」
ACCEPTED_COUNT = 10_000


class _HugeCountReachedDraw(AssertionError):
    """上限を超える count が抽選処理まで届いてしまったことを示す。"""


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _test_roll_url(project_id: int, gacha_set_id: int, *, detail: bool = False) -> str:
    url = f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll"
    return f"{url}?detail=rolls" if detail else url


def _install_draw_guard(monkeypatch) -> list[int]:
    """抽選に渡された k を記録し、呼ばれた時点で失敗させる（巨大なリストを作らせない）。

    実装の入口は gacha_engine が使う名前なので、gacha_engine 側を差し替える。
    """
    from app.services import gacha_engine

    drawn_counts: list[int] = []

    def guard(prizes, probabilities, k):
        drawn_counts.append(k)
        raise _HugeCountReachedDraw(f"上限を超える count={k} が抽選に渡された")

    monkeypatch.setattr(gacha_engine, "weighted_random_select_many", guard)
    return drawn_counts


async def _post_test_roll(client, token: str, project_id: int, gacha_set_id: int, payload: dict, *, detail: bool = False):
    """巨大 count が抽選に届いたときは、応答の代わりにその失敗を持ち帰る。"""
    try:
        return await client.post(
            _test_roll_url(project_id, gacha_set_id, detail=detail),
            json=payload,
            headers=_headers(token),
        )
    except _HugeCountReachedDraw as exc:
        return exc


async def _create_repeatable_set(db_session: AsyncSession, project_id: int, file_id: int) -> GachaSet:
    """在庫が無限の繰り返し型ガチャ（報告の「在庫が無限のガチャ」に当たる）。"""
    gacha_set = GachaSet(
        project_id=project_id,
        name="example-count-cap-set",
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    db_session.add(
        GachaPrize(
            gacha_set_id=gacha_set.id,
            file_id=file_id,
            name="example-prize",
            weight=100,
            is_lose=False,
        )
    )
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def test_test_roll_count_over_cap_returns_422(
    client,
    monkeypatch,
    test_user_token: str,
    test_project,
    test_target,
    test_file,
    db_session,
):
    gacha_set = await _create_repeatable_set(db_session, test_project.id, test_file.id)
    _install_draw_guard(monkeypatch)

    response = await _post_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        {"target_id": test_target.id, "count": OVER_CAP},
    )

    assert not isinstance(response, _HugeCountReachedDraw), str(response)
    assert response.status_code == 422


async def test_test_roll_count_over_cap_does_not_reach_draw(
    client,
    monkeypatch,
    test_user_token: str,
    test_project,
    test_target,
    test_file,
    db_session,
):
    gacha_set = await _create_repeatable_set(db_session, test_project.id, test_file.id)
    drawn_counts = _install_draw_guard(monkeypatch)

    await _post_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        {"target_id": test_target.id, "count": OVER_CAP},
    )

    assert drawn_counts == []


async def test_test_roll_count_over_cap_with_name_only_returns_422(
    client,
    monkeypatch,
    test_user_token: str,
    test_project,
    test_file,
    db_session,
):
    """報告の「メンバーを選ばなくても試し引きできる」経路でも上限が効く。"""
    gacha_set = await _create_repeatable_set(db_session, test_project.id, test_file.id)
    _install_draw_guard(monkeypatch)

    response = await _post_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        {"name": "example-listener", "count": OVER_CAP},
    )

    assert not isinstance(response, _HugeCountReachedDraw), str(response)
    assert response.status_code == 422


async def test_test_roll_count_over_cap_with_rolls_detail_returns_422(
    client,
    monkeypatch,
    test_user_token: str,
    test_project,
    test_target,
    test_file,
    db_session,
):
    """detail=rolls を付けても上限の判定を迂回できない。"""
    gacha_set = await _create_repeatable_set(db_session, test_project.id, test_file.id)
    _install_draw_guard(monkeypatch)

    response = await _post_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        {"target_id": test_target.id, "count": OVER_CAP},
        detail=True,
    )

    assert not isinstance(response, _HugeCountReachedDraw), str(response)
    assert response.status_code == 422


async def test_test_roll_10000_rolls_succeeds(
    client,
    test_user_token: str,
    test_project,
    test_target,
    test_file,
    db_session,
):
    gacha_set = await _create_repeatable_set(db_session, test_project.id, test_file.id)

    response = await client.post(
        _test_roll_url(test_project.id, gacha_set.id),
        json={"target_id": test_target.id, "count": ACCEPTED_COUNT},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200, response.text[:300]
    assert response.json()["total_rolls"] == ACCEPTED_COUNT


async def test_test_roll_10000_rolls_with_rolls_detail_returns_all_results(
    client,
    test_user_token: str,
    test_project,
    test_target,
    test_file,
    db_session,
):
    gacha_set = await _create_repeatable_set(db_session, test_project.id, test_file.id)

    response = await client.post(
        _test_roll_url(test_project.id, gacha_set.id, detail=True),
        json={"target_id": test_target.id, "count": ACCEPTED_COUNT},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200, response.text[:300]
    body = response.json()
    assert body["total_rolls"] == ACCEPTED_COUNT
    assert len(body["results"]) == ACCEPTED_COUNT
