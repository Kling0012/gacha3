import subprocess
from pathlib import Path


def test_local_import_immediately_saves_before_debounce() -> None:
    test_dir = Path(__file__).resolve().parent
    result = subprocess.run(
        [
            "node",
            "--experimental-strip-types",
            "--no-warnings",
            str(test_dir / "run_node_test.mjs"),
        ],
        cwd=test_dir,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, (
        f"Node test failed\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
