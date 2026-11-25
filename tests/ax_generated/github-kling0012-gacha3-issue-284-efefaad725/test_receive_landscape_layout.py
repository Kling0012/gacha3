from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


RECEIVE_VIEW = Path("frontend/src/views/Receive.vue")
GLOBAL_STYLE = Path("frontend/src/style.css")
LANDSCAPE_MAX_HEIGHT = 500
MOBILE_MAX_WIDTH = 767


@dataclass(frozen=True)
class CssRule:
    selector: str
    declarations: dict[str, str]
    media: str


class ReceiveLayoutContract:
    """受信ページの横向き CSS 契約を検査する入口。"""

    @classmethod
    def load(cls) -> "ReceiveLayoutContract":
        markup = RECEIVE_VIEW.read_text(encoding="utf-8")
        rules: list[CssRule] = []
        rules.extend(cls._parse_css(GLOBAL_STYLE.read_text(encoding="utf-8")))
        receive_style = re.search(r"<style[^>]*>(.*?)</style>", markup, re.DOTALL)
        if receive_style is None:
            raise AssertionError("Receive.vue に scoped CSS がありません")
        rules.extend(cls._parse_css(receive_style.group(1)))
        return cls(markup, rules)

    def __init__(self, markup: str, rules: list[CssRule]) -> None:
        self.markup = markup
        self.rules = rules

    @property
    def base_rules(self) -> list[CssRule]:
        return [rule for rule in self.rules if not rule.media]

    @property
    def mobile_rules(self) -> list[CssRule]:
        return [rule for rule in self.rules if self._is_mobile_media(rule.media)]

    @property
    def landscape_rules(self) -> list[CssRule]:
        return [rule for rule in self.rules if self._is_landscape_media(rule.media)]

    @property
    def landscape_media(self) -> list[str]:
        return sorted({rule.media for rule in self.landscape_rules})

    def declarations(self, rules: list[CssRule], selector: str) -> dict[str, str]:
        merged: dict[str, str] = {}
        for rule in rules:
            if rule.selector == selector:
                merged.update(rule.declarations)
        return merged

    def landscape_declarations(self, selector: str) -> dict[str, str]:
        merged: dict[str, str] = {}
        for base_selector in self._base_context(selector):
            merged.update(self.declarations(self.base_rules, base_selector))
        for rule in self.landscape_rules:
            if rule.selector == selector:
                self._apply_declarations(merged, rule.declarations)
        return merged

    def line_has_class_and_marker(self, selector_class: str, marker: str) -> bool:
        return any(
            selector_class in classes.split() and marker in line
            for line in self.markup.splitlines()
            for classes in re.findall(r'class="([^"]*)"', line)
        )

    @staticmethod
    def px_or_none(value: str | None) -> float | None:
        if value is None:
            return None
        value = value.split("!", 1)[0].strip().lower()
        match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))px", value)
        if match:
            return float(match.group(1))
        if value.startswith("calc(") and value.endswith(")"):
            tokens = re.findall(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))px|([()+\-*/])", value[5:-1])
            if not tokens or any(not kind and not operator for kind, operator in tokens):
                return None
            expression = " ".join(kind if operator == "" else operator for kind, operator in tokens)
            if not re.fullmatch(r"[0-9.+\-*/ ()]+", expression):
                return None
            try:
                return float(eval(expression, {"__builtins__": {}}, {}))
            except (ArithmeticError, SyntaxError):
                return None
        return None

    @classmethod
    def _base_context(cls, selector: str) -> list[str]:
        if selector.startswith(".page.recv"):
            context = [".page", ".recv"]
            if ".has-action" in selector:
                context.append(".has-action")
            return context
        if selector == ".section.grp":
            return [".section", ".grp"]
        return [selector]

    @classmethod
    def _apply_declarations(cls, merged: dict[str, str], declarations: dict[str, str]) -> None:
        for name, value in declarations.items():
            merged[name] = value
            if name == "padding":
                parts = value.split()
                if len(parts) == 1:
                    merged.update({"padding-top": parts[0], "padding-right": parts[0], "padding-bottom": parts[0], "padding-left": parts[0]})
                elif len(parts) == 2:
                    merged.update({"padding-top": parts[0], "padding-right": parts[1], "padding-bottom": parts[0], "padding-left": parts[1]})
                elif len(parts) == 3:
                    merged.update({"padding-top": parts[0], "padding-right": parts[1], "padding-bottom": parts[2], "padding-left": parts[1]})
                elif len(parts) == 4:
                    merged.update({"padding-top": parts[0], "padding-right": parts[1], "padding-bottom": parts[2], "padding-left": parts[3]})
            elif name == "padding-inline":
                values = value.split()
                if len(values) == 1:
                    merged.update({"padding-left": values[0], "padding-right": values[0]})
                elif len(values) == 2:
                    merged.update({"padding-left": values[0], "padding-right": values[1]})
            elif name == "gap":
                values = value.split()
                if len(values) == 1:
                    merged.update({"row-gap": values[0], "column-gap": values[0]})
                elif len(values) == 2:
                    merged.update({"row-gap": values[0], "column-gap": values[1]})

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
        if "orientation" in media or "max-width" not in media:
            return False
        widths = [int(match.group(1)) for match in re.finditer(r"max-width\s*:\s*(\d+)px", media)]
        return bool(widths) and all(width <= MOBILE_MAX_WIDTH for width in widths)

    @staticmethod
    def _is_landscape_media(media: str) -> bool:
        normalized = media.replace(" ", "").lower()
        if "orientation:landscape" not in normalized:
            return False
        heights = [int(match.group(1)) for match in re.finditer(r"max-height\s*:\s*(\d+)px", media)]
        return bool(heights) and all(height <= LANDSCAPE_MAX_HEIGHT for height in heights)


def test_landscape_rules_are_separate_from_portrait_rules() -> None:
    contract = ReceiveLayoutContract.load()

    assert contract.landscape_rules
    for media in contract.landscape_media:
        assert "orientation:landscape" in media.replace(" ", "").lower()
        heights = [int(match.group(1)) for match in re.finditer(r"max-height\s*:\s*(\d+)px", media)]
        assert heights and all(height <= LANDSCAPE_MAX_HEIGHT for height in heights)
        assert "max-width" not in media
    for media in {rule.media for rule in contract.mobile_rules}:
        assert "orientation" not in media
        assert "max-width" in media


def test_landscape_actionbar_height_stays_at_or_below_64px() -> None:
    contract = ReceiveLayoutContract.load()
    actionbar = contract.landscape_declarations(".actionbar")
    button = contract.landscape_declarations(".actionbar .btn.primary.big")
    button_height = contract.px_or_none(button.get("min-height"))
    padding_top = contract.px_or_none(actionbar.get("padding-top"))
    padding_bottom = contract.px_or_none(actionbar.get("padding-bottom"))
    fixed_height = contract.px_or_none(actionbar.get("height"))
    minimum_height = contract.px_or_none(actionbar.get("min-height"))

    assert button_height is not None and button_height >= 44
    assert padding_top is not None and padding_top >= 0
    assert padding_bottom is not None and padding_bottom >= 0
    declared_box_height = fixed_height if fixed_height is not None else minimum_height
    if declared_box_height is not None:
        assert declared_box_height <= 64
    else:
        assert button_height + padding_top + padding_bottom <= 64


def test_landscape_save_button_keeps_44px_touch_target() -> None:
    contract = ReceiveLayoutContract.load()
    button = contract.landscape_declarations(".actionbar .btn.primary.big")
    button_height = contract.px_or_none(button.get("min-height"))

    assert contract.line_has_class_and_marker("primary", "まとめて保存")
    assert button_height is not None and button_height >= 44
    assert button.get("display") != "none"
    assert button.get("visibility") != "hidden"


def test_landscape_content_reserves_room_below_first_prize_row() -> None:
    contract = ReceiveLayoutContract.load()
    actionbar = contract.landscape_declarations(".actionbar")
    page = contract.landscape_declarations(".page.recv.has-action")
    button_height = contract.px_or_none(contract.landscape_declarations(".actionbar .btn.primary.big").get("min-height"))
    padding_top = contract.px_or_none(actionbar.get("padding-top"))
    padding_bottom = contract.px_or_none(actionbar.get("padding-bottom"))
    fixed_height = contract.px_or_none(actionbar.get("height"))
    minimum_height = contract.px_or_none(actionbar.get("min-height"))
    content_padding_bottom = contract.px_or_none(page.get("padding-bottom"))

    assert button_height is not None
    assert padding_top is not None and padding_bottom is not None
    declared_box_height = fixed_height if fixed_height is not None else minimum_height
    band_height = button_height + padding_top + padding_bottom if declared_box_height is None else declared_box_height
    assert content_padding_bottom is not None and content_padding_bottom >= max(64, band_height)


def test_landscape_hides_supplementary_counts() -> None:
    contract = ReceiveLayoutContract.load()
    count_locations = [
        ("toc-a", "{{ g.name }}"),
        ("gname", "{{ g.name }}"),
        ("val", "{{ histTotal"),
    ]

    for class_name, text in count_locations:
        assert contract.line_has_class_and_marker(class_name, text)
    assert contract.landscape_declarations(".aux-count").get("display") == "none"


def test_landscape_header_is_arranged_on_one_horizontal_line() -> None:
    contract = ReceiveLayoutContract.load()
    head = contract.landscape_declarations(".head")
    toc = contract.landscape_declarations(".toc")
    display = head.get("display")

    assert display in {"flex", "grid"}
    if display == "flex":
        assert head.get("flex-direction", "row") == "row"
    else:
        assert head.get("grid-auto-flow", "") == "column"
    assert head.get("align-items") == "center"
    assert toc.get("flex-wrap") == "nowrap"
    assert toc.get("overflow-x") == "auto"


def test_landscape_page_column_fills_available_width() -> None:
    contract = ReceiveLayoutContract.load()
    page = contract.landscape_declarations(".page.recv")
    max_width = page.get("max-width")
    left_padding = contract.px_or_none(page.get("padding-left"))
    right_padding = contract.px_or_none(page.get("padding-right"))

    assert max_width in {"none", "100%"}
    assert left_padding is not None and 0 <= left_padding <= 16
    assert right_padding is not None and 0 <= right_padding <= 16
    assert page.get("min-width") == "0"


def test_landscape_first_prize_row_fits_above_the_band_at_both_sizes() -> None:
    contract = ReceiveLayoutContract.load()
    head = contract.landscape_declarations(".head")
    head_height = contract.px_or_none(head.get("max-height")) or contract.px_or_none(head.get("height"))
    row_gap = contract.px_or_none(contract.landscape_declarations(".page.recv").get("row-gap"))
    group_padding_top = contract.px_or_none(contract.landscape_declarations(".section.grp").get("padding-top"))
    group_head = contract.landscape_declarations(".ghead")
    group_head_height = contract.px_or_none(group_head.get("max-height")) or contract.px_or_none(group_head.get("height"))
    prize_row = contract.landscape_declarations(".list .item")
    prize_row_height = contract.px_or_none(prize_row.get("max-height")) or contract.px_or_none(prize_row.get("height"))

    assert head_height is not None and head_height <= 120
    assert row_gap is not None and row_gap <= 8
    assert group_padding_top is not None and group_padding_top <= 4
    assert group_head_height is not None and group_head_height <= 48
    assert prize_row_height is not None and prize_row_height <= 96
    first_row_bottom = head_height + row_gap + group_padding_top + group_head_height + prize_row_height
    assert first_row_bottom <= 360 - 64
    assert LANDSCAPE_MAX_HEIGHT >= 360


def test_landscape_compaction_does_not_hide_content_controls() -> None:
    contract = ReceiveLayoutContract.load()

    for rule in contract.landscape_rules:
        if rule.declarations.get("display") == "none":
            assert rule.selector == ".aux-count"
    save_button = contract.landscape_declarations(".actionbar .btn.primary.big")
    save_button_height = contract.px_or_none(save_button.get("min-height"))
    assert save_button.get("visibility") != "hidden"
    assert save_button.get("display") != "none"
    assert save_button_height is not None and save_button_height >= 44


def test_portrait_and_desktop_layout_contracts_are_preserved() -> None:
    contract = ReceiveLayoutContract.load()
    portrait_button = contract.declarations(contract.mobile_rules, ".actionbar .btn.primary.big")
    portrait_aux = contract.declarations(contract.mobile_rules, ".aux-count")
    base_page = contract.declarations(contract.base_rules, ".page")
    base_aux = contract.declarations(contract.base_rules, ".aux-count")

    assert portrait_button.get("width") == "100%"
    assert portrait_button.get("min-height") == "64px"
    assert portrait_aux.get("display") == "none"
    assert base_page.get("max-width") == "600px"
    assert base_aux.get("display") is None
