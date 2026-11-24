import os
import subprocess
from pathlib import Path


def test_import_json_immediately_saves_imported_gacha_and_draw() -> None:
    test_dir = Path(__file__).parent
    test_path = test_dir / "import_json_immediate_save.test.ts"
    loader_path = test_dir / "vue-loader.mjs"
    result = subprocess.run(
        [
            "node",
            "--experimental-strip-types",
            "--no-warnings",
            "--experimental-loader",
            f"file://{loader_path}",
            "--test",
            str(test_path),
        ],
        cwd=Path(__file__).resolve().parents[3] / "frontend",
        env={**os.environ, "GACHA3_FRONTEND_ROOT": str(Path(__file__).resolve().parents[3] / "frontend")},
        check=False,
    )
    assert result.returncode == 0
