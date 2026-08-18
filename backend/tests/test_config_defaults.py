"""
Config default tests — safe defaults when the environment is silent.

Guards the fail-safe defaults: DEBUG must be off unless explicitly enabled,
because DEBUG=True turns on SQL echo logging and debug-level logs.
"""
from app.config import Settings


def test_debug_defaults_to_false():
    """環境変数未設定なら DEBUG は False（fail-safe）"""
    settings = Settings(_env_file=None, ENVIRONMENT="development")
    assert settings.DEBUG is False


def test_debug_true_is_honored_when_explicit():
    """DEBUG=true が明示されれば有効になる（開発環境は .env.dev で明示指定）"""
    import os
    os.environ["DEBUG"] = "true"
    try:
        settings = Settings(_env_file=None, ENVIRONMENT="development")
        assert settings.DEBUG is True
    finally:
        del os.environ["DEBUG"]


def test_debug_source_files_declare_it_explicitly():
    """dev / prod の環境ファイルが DEBUG を明示している（黙示既定に依存しない）"""
    from pathlib import Path

    env_dir = Path(__file__).resolve().parent.parent
    dev = (env_dir / ".env.dev").read_text(encoding="utf-8")
    assert "\nDEBUG=true" in dev or dev.startswith("DEBUG=true"), \
        "backend/.env.dev must keep DEBUG=true explicit"

    example = (env_dir / ".env.example").read_text(encoding="utf-8")
    assert "DEBUG=" in example, "backend/.env.example should document DEBUG"
