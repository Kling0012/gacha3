"""#229: 端末モードで読み込み（importJson）の直後にページを移っても中身が残る。

振る舞いは frontend/src/store/workspace.ts にあるので、node の試験（同じ場所の
case_*.test.ts）を走らせて確かめる。frontend/node_modules が無い入れ物でも動くよう、
register.mjs が NODE_PATH の vue を ESM に教える。
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parents[2] / "frontend"


def run_case(name: str) -> None:
    node = shutil.which("node")
    assert node, "node が見つかりません"
    case = HERE / f"{name}.test.ts"
    assert case.is_file(), f"試験がありません: {case}"
    proc = subprocess.run(
        [
            node,
            "--experimental-strip-types",
            "--no-warnings",
            "--import",
            str(HERE / "register.mjs"),
            "--test",
            str(case),
        ],
        cwd=FRONTEND,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, f"{name} が落ちました\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"


def test_import_json_saves_immediately_without_waiting_debounce() -> None:
    """読み込みの直後（150 ミリ秒以内）に、読み込んだガチャ・記録が保存に入っている。"""
    run_case("case_import_saves_immediately")


def test_non_import_change_still_waits_for_debounce() -> None:
    """読み込み以外の変更は、今まで通り 150 ミリ秒まとめて書く（すぐ保存にしない）。"""
    run_case("case_other_change_waits")


def test_broken_json_keeps_saved_workspace() -> None:
    """読めないファイルを読み込んでも、保存してある中身を消さない。"""
    run_case("case_broken_json_keeps_saved")


def test_foreign_format_keeps_saved_workspace() -> None:
    """ガチャボックスの書き出しでない JSON を読み込んでも、保存の中身を置き換えない。"""
    run_case("case_foreign_format_keeps_saved")
