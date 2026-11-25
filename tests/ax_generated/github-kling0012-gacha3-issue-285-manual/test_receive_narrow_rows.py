"""#285 受け取りページ: 狭い縦のスマホで、景品の名前と本文の列を広く取る。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SRC = next(Path(__file__).parents[1].glob("github-kling0012-gacha3-issue-282-*/test_receive_mobile_layout.py"))
_spec = importlib.util.spec_from_file_location("receive_layout_282", _SRC)
_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _mod
_spec.loader.exec_module(_mod)
ReceiveLayoutContract = _mod.ReceiveLayoutContract


def _portrait(contract):
    rules = [r for r in contract.mobile_rules if "orientation: portrait" in r.media]
    assert rules, "縦のスマホ（max-width ≤ 767px and orientation: portrait）の規則がありません"
    return rules


def test_row_buttons_show_icon_only_with_labels_kept() -> None:
    contract = ReceiveLayoutContract.load()
    rules = _portrait(contract)
    assert contract.declarations(rules, ".list .btn.quiet .lbl").get("display") == "none"
    btn = contract.declarations(rules, ".list .btn.quiet")
    assert btn.get("min-width") == "48px" and btn.get("padding") == "0"
    # ボタンの文字は lbl に包み、読み上げ用の aria-label は残す
    for word in ("開く", "試着", "'コピー'", "'保存'"):
        assert any("lbl" in line and word in line and "aria-label" in line for line in contract.markup.splitlines()), word


def test_rarity_column_fits_its_text_on_narrow_portrait() -> None:
    contract = ReceiveLayoutContract.load()
    assert contract.declarations(_portrait(contract), ".rar").get("width") == "auto"


def test_text_body_is_clamped_to_two_lines() -> None:
    contract = ReceiveLayoutContract.load()
    txt = contract.declarations(contract.base_rules, ".txt")
    assert txt.get("-webkit-line-clamp") == "2"
    assert txt.get("display") == "-webkit-box"


def test_desktop_row_layout_is_unchanged() -> None:
    contract = ReceiveLayoutContract.load()
    assert contract.declarations(contract.base_rules, ".rar").get("width") == "52px"
    assert contract.declarations(contract.base_rules, ".list .btn.quiet .lbl") == {}
