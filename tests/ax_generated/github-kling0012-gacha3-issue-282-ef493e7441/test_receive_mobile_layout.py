from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


RECEIVE_VIEW = Path("frontend/src/views/Receive.vue")
MOBILE_MAX_WIDTH = 767


@dataclass(frozen=True)
class CssRule:
    selector: str
    declarations: dict[str, str]
    media: str


class ReceiveLayoutContract:
    """受信ページの template と scoped CSS を検査する入口。"""

    @classmethod
    def load(cls) -> "ReceiveLayoutContract":
        source = RECEIVE_VIEW.read_text(encoding="utf-8")
        style_match = re.search(r"<style[^>]*>(.*?)</style>", source, re.DOTALL)
        if style_match is None:
            raise AssertionError("Receive.vue に scoped CSS がありません")
        return cls(source, cls._parse_css(style_match.group(1)))

    def __init__(self, markup: str, rules: list[CssRule]) -> None:
        self.markup = markup
        self.rules = rules

    def line_has_class_and_marker(self, selector_class: str, marker: str) -> bool:
        return any(
            selector_class in classes.split() and marker in line
            for line in self.markup.splitlines()
            for classes in re.findall(r'class="([^"]*)"', line)
        )

    @property
    def mobile_rules(self) -> list[CssRule]:
        return [rule for rule in self.rules if self._is_mobile_media(rule.media)]

    @property
    def base_rules(self) -> list[CssRule]:
        return [rule for rule in self.rules if not rule.media]

    def declarations(self, rules: list[CssRule], selector: str) -> dict[str, str]:
        merged: dict[str, str] = {}
        for rule in rules:
            if rule.selector == selector:
                merged.update(rule.declarations)
        return merged

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.replace("\n", " ").split())

    @staticmethod
    def _block_end(css: str, opening_brace: int) -> int:
        depth = 0
        for index in range(opening_brace, len(css)):
            if css[index] == "{":
                depth += 1
            elif css[index] == "}":
                depth -= 1
                if depth == 0:
                    return index
        raise AssertionError("CSS の波括弧が閉じていません")

    @classmethod
    def _parse_css(cls, css: str, media: str = "") -> list[CssRule]:
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
        rules: list[CssRule] = []
        position = 0
        while position < len(css):
            opening_brace = css.find("{", position)
            if opening_brace < 0:
                break
            selector = cls._normalize(css[position:opening_brace])
            block_end = cls._block_end(css, opening_brace)
            body = css[opening_brace + 1 : block_end]
            if selector.startswith("@media"):
                rules.extend(cls._parse_css(body, cls._normalize(selector)))
            else:
                declarations_text = cls._remove_nested_blocks(body)
                declarations = {}
                for declaration in declarations_text.split(";"):
                    name, separator, value = declaration.partition(":")
                    if separator:
                        declarations[cls._normalize(name).lower()] = cls._normalize(value)
                rules.append(CssRule(selector, declarations, media))
            position = block_end + 1
        return rules

    @classmethod
    def _remove_nested_blocks(cls, body: str) -> str:
        result = body
        while True:
            opening_brace = result.find("{")
            if opening_brace < 0:
                return result
            block_end = cls._block_end(result, opening_brace)
            selector_start = max(result.rfind("}", 0, opening_brace), result.rfind(";", 0, opening_brace))
            result = result[: selector_start + 1] + result[block_end + 1 :]

    @staticmethod
    def _is_mobile_media(media: str) -> bool:
        if "max-width" not in media:
            return False
        widths = [int(match.group(1)) for match in re.finditer(r"max-width\s*:\s*(\d+)px", media)]
        return bool(widths) and all(width <= MOBILE_MAX_WIDTH for width in widths)


def test_mobile_primary_receive_button_is_full_width_and_large() -> None:
    contract = ReceiveLayoutContract.load()
    declarations = contract.declarations(
        contract.mobile_rules,
        ".actionbar .btn.primary.big",
    )

    assert declarations.get("width") == "100%"
    assert declarations.get("min-height") == "64px"


def test_mobile_row_action_buttons_meet_touch_target() -> None:
    contract = ReceiveLayoutContract.load()
    declarations = contract.declarations(contract.mobile_rules, ".list .btn.quiet")

    # #285 で縦のスマホはアイコンだけの 48px 角になった。タップ領域は 48×48px 以上を保つ
    assert int(declarations.get("min-width", "0px").removesuffix("px")) >= 48
    assert declarations.get("min-height") == "48px"


def test_mobile_supplementary_counts_are_hidden() -> None:
    contract = ReceiveLayoutContract.load()
    count_locations = [
        ("toc-a", "{{ g.name }}"),
        ("gname", "{{ g.name }}"),
        ("val", "{{ histTotal"),
    ]

    for class_name, text in count_locations:
        assert contract.line_has_class_and_marker(class_name, text), (
            f"{class_name} の補助件数に aux-count を付けてください"
        )
    assert contract.declarations(contract.mobile_rules, ".aux-count").get("display") == "none"


def test_supplementary_counts_remain_visible_on_desktop() -> None:
    contract = ReceiveLayoutContract.load()

    assert contract.declarations(contract.base_rules, ".aux-count").get("display") is None
