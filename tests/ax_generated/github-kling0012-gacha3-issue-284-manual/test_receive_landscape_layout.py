"""#284 受け取りページ: 高さの低い横向きのスマホで、最初の画面に景品の行が見える。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import re

_SRC = next(Path(__file__).parents[1].glob("github-kling0012-gacha3-issue-282-*/test_receive_mobile_layout.py"))
_spec = importlib.util.spec_from_file_location("receive_layout_282", _SRC)
_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _mod
_spec.loader.exec_module(_mod)
ReceiveLayoutContract = _mod.ReceiveLayoutContract


def _landscape(media: str) -> bool:
    m = re.search(r"max-height\s*:\s*(\d+)px", media)
    return "orientation: landscape" in media and m is not None and int(m.group(1)) <= 500 and "max-width" not in media


def _rules(contract):
    rules = [r for r in contract.rules if _landscape(r.media)]
    assert rules, "高さの低い横向き（orientation: landscape and max-height ≤ 500px）の規則がありません"
    return rules


def _px(value: str | None) -> int:
    assert value is not None and value.endswith("px"), value
    return int(value[:-2])


def test_landscape_rules_are_separate_from_portrait_mobile() -> None:
    contract = ReceiveLayoutContract.load()
    _rules(contract)
    for rule in contract.mobile_rules:
        assert "landscape" not in rule.media


def test_landscape_actionbar_is_short_but_tappable() -> None:
    contract = ReceiveLayoutContract.load()
    rules = _rules(contract)
    bar = contract.declarations(rules, ".actionbar")
    btn = contract.declarations(rules, ".actionbar .btn.primary.big")
    pad = bar.get("padding", "")
    m = re.fullmatch(r"var\(--space-(\d)\)(?: .*)?", pad)
    assert m and int(m.group(1)) <= 2, f"帯の上下の余白は space-2 以下: {pad!r}"
    assert "env(safe-area-inset-bottom)" in pad
    h = _px(btn.get("min-height"))
    assert 44 <= h <= 48
    assert h + 2 * 8 <= 64


def test_landscape_hides_supplementary_counts() -> None:
    contract = ReceiveLayoutContract.load()
    assert contract.declarations(_rules(contract), ".aux-count").get("display") == "none"


def test_landscape_header_is_one_line_and_column_is_wide() -> None:
    contract = ReceiveLayoutContract.load()
    rules = _rules(contract)
    head = contract.declarations(rules, ".head")
    assert head.get("display") == "flex"
    assert contract.declarations(rules, ".toc").get("flex-wrap") == "nowrap"
    assert contract.declarations(rules, ".recv").get("max-width") == "none"
