import pathlib
import subprocess

TEST_DIR = pathlib.Path(__file__).resolve().parent
FRONTEND = TEST_DIR.parents[2] / "frontend"


def test_local_import_immediate_save() -> None:
    subprocess.run(
        [
            "node",
            "--experimental-strip-types",
            "--no-warnings",
            "--experimental-loader",
            str(TEST_DIR / "vue_stub_loader.mjs"),
            "--test",
            str(TEST_DIR / "local_import_immediate_save.test.mts"),
        ],
        cwd=FRONTEND,
        check=True,
    )
