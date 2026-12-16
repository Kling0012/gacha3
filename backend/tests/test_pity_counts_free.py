"""天井の累計に配ポスの無料分を数えるかどうか（ガチャごとの設定）。既定は数えない（#124 の動きのまま）。"""
from pathlib import Path

import sqlalchemy as sa

from tests.test_pity_paid_124 import H, _activate, _gacha


async def _roll_with_haipos(client, h, base, tid):
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 2, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text


async def test_default_gacha_does_not_count_free_rolls(client, test_user_token, test_project, test_target):
    """既定のガチャは、配ポスの無料分を天井の累計に数えない。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, _ = await _gacha(client, h, pid, [("A", 1)], free_roll_count=3)
    await _activate(client, h, base)

    await _roll_with_haipos(client, h, base, tid)

    prog = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress?target_id={tid}", headers=h)).json()
    assert prog["rolls"] == 2


async def test_gacha_set_to_count_free_rolls_counts_them(client, test_user_token, test_project, test_target):
    """「無料の回も含める」に切り替えたガチャは、配ポスの無料分も天井の累計に数える。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, _ = await _gacha(client, h, pid, [("A", 1)], free_roll_count=3)
    r = await client.patch(base, json={"pity_counts_free": True}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["pity_counts_free"] is True
    await _activate(client, h, base)

    await _roll_with_haipos(client, h, base, tid)

    prog = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress?target_id={tid}", headers=h)).json()
    assert prog["rolls"] == 5


def test_migration_keeps_existing_gachas_uncounted():
    """migration pity_counts_free_001: 列を足し、既存のガチャは「数えない」。戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    revs = {r.revision: r for r in ScriptDirectory.from_config(cfg).walk_revisions()}
    assert "pity_counts_free_001" in revs
    mig = revs["pity_counts_free_001"].module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE gacha_sets (id INTEGER PRIMARY KEY)")
        c.exec_driver_sql("INSERT INTO gacha_sets (id) VALUES (1)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        assert c.exec_driver_sql("SELECT pity_counts_free FROM gacha_sets").scalar() == 0
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "pity_counts_free" not in {x["name"] for x in sa.inspect(c).get_columns("gacha_sets")}
