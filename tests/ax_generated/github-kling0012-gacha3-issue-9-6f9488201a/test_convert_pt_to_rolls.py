"""convert_pt_to_rolls の受け入れ試験（issue #9）。

表の 9 行を 1 行 1 試験にし、1000 連の境界と、DB・HTTP に触れないことを確かめる。
実装が無い段では、入口の import を各試験の中で行い、未実装として明示的に赤にする。
"""
import socket

import pytest
from sqlalchemy.engine import Engine


BUNDLE_3000_FOR_11 = {"bundle_count": 11, "bundle_price": 3000}
BUNDLE_5000_FOR_20 = {"bundle_count": 20, "bundle_price": 5000}


def _convert_pt_to_rolls(pt, pt_per_roll, bundles):
    try:
        from app.services.pt import convert_pt_to_rolls
    except ModuleNotFoundError as exc:
        if exc.name == "app.services.pt":
            pytest.fail("app.services.pt.convert_pt_to_rolls がまだ実装されていません")
        raise
    except ImportError as exc:
        if "convert_pt_to_rolls" in str(exc):
            pytest.fail("app.services.pt.convert_pt_to_rolls がまだ実装されていません")
        raise
    return convert_pt_to_rolls(pt, pt_per_roll, bundles)


def test_convert_pt_to_rolls_one_single_roll_price_returns_one_roll():
    assert _convert_pt_to_rolls(300, 300, [BUNDLE_3000_FOR_11]) == (1, 300, 0)


def test_convert_pt_to_rolls_exact_bundle_price_returns_bundle_rolls():
    assert _convert_pt_to_rolls(3000, 300, [BUNDLE_3000_FOR_11]) == (11, 3000, 0)


def test_convert_pt_to_rolls_below_bundle_plus_one_roll_stays_at_bundle_rolls():
    assert _convert_pt_to_rolls(3299, 300, [BUNDLE_3000_FOR_11]) == (11, 3000, 299)


def test_convert_pt_to_rolls_bundle_plus_one_roll_price_returns_bundle_plus_one():
    assert _convert_pt_to_rolls(3300, 300, [BUNDLE_3000_FOR_11]) == (12, 3300, 0)


def test_convert_pt_to_rolls_two_bundles_and_one_roll_returns_23_rolls():
    assert _convert_pt_to_rolls(6500, 300, [BUNDLE_3000_FOR_11]) == (23, 6300, 200)


def test_convert_pt_to_rolls_two_bundle_options_picks_bigger_bundle():
    bundles = [BUNDLE_3000_FOR_11, BUNDLE_5000_FOR_20]
    assert _convert_pt_to_rolls(5000, 300, bundles) == (20, 5000, 0)


def test_convert_pt_to_rolls_two_bundle_options_combines_both_bundles():
    bundles = [BUNDLE_3000_FOR_11, BUNDLE_5000_FOR_20]
    assert _convert_pt_to_rolls(8000, 300, bundles) == (31, 8000, 0)


def test_convert_pt_to_rolls_without_bundles_uses_only_single_rolls():
    assert _convert_pt_to_rolls(95, 10, []) == (9, 90, 5)


def test_convert_pt_to_rolls_below_single_roll_price_raises_value_error():
    with pytest.raises(ValueError):
        _convert_pt_to_rolls(299, 300, [BUNDLE_3000_FOR_11])


def test_convert_pt_to_rolls_exactly_1000_rolls_is_allowed():
    assert _convert_pt_to_rolls(1000, 1, []) == (1000, 1000, 0)


def test_convert_pt_to_rolls_over_1000_rolls_is_allowed():  # 2026-11-22 上限 1000 を外した
    assert _convert_pt_to_rolls(1001, 1, []) == (1001, 1001, 0)


def test_convert_pt_to_rolls_does_not_use_db_or_http(monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("convert_pt_to_rolls は DB・HTTP に触れてはいけない")

    monkeypatch.setattr(socket.socket, "connect", _forbidden)
    monkeypatch.setattr(socket, "create_connection", _forbidden)
    monkeypatch.setattr(Engine, "connect", _forbidden)

    assert _convert_pt_to_rolls(3300, 300, [BUNDLE_3000_FOR_11]) == (12, 3300, 0)
