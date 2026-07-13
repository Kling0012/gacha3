"""ブランド名（ガチャボックス）の回帰テスト。

17d066b でサイト名を「ガチャボックス」にリブランドしたが、env テンプレート
(backend/.env.example, backend/.env.prod.example) の APP_NAME が旧称
「ガチャツール3.0」のまま残り、本番 .env がそれをコピーしたため health の
app 名が旧称になっていた。この直し忘れを検出する。
"""
import pathlib

from app.config import Settings

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_config_default_app_name_is_gachabox():
    """config.py のデフォルト APP_NAME が「ガチャボックス」であること。

    .env に依存しない（クラス定義のデフォルト値を直接検証）。
    """
    default = Settings.model_fields["APP_NAME"].default
    assert default == "ガチャボックス"


def test_env_templates_use_rebranded_name():
    """env テンプレートの APP_NAME が「ガチャボックス」で、旧称を含まないこと。

    新環境構築時に cp で .env が作られるため、テンプレートの古い名前が
    そのまま本番に流入するのを防ぐ。
    """
    templates = [
        PROJECT_ROOT / "backend" / ".env.example",
        PROJECT_ROOT / "backend" / ".env.prod.example",
    ]
    for tpl in templates:
        content = tpl.read_text(encoding="utf-8")
        assert "ガチャツール3.0" not in content, f"{tpl.name} に旧ブランド名が残存"
        assert "APP_NAME=ガチャボックス" in content, f"{tpl.name} の APP_NAME が不正"
