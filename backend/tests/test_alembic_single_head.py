"""migration の head は常に 1 本（並行でマージされた PR が分岐を作ると `alembic upgrade head` が失敗する）。"""
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_has_single_head():
    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    heads = ScriptDirectory.from_config(cfg).get_heads()
    assert len(heads) == 1, f"alembic の head が {len(heads)} 本: {heads}（merge migration でつなぐ）"
