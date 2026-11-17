"""リポジトリの根から backend の試験の土台（fixture）を使えるようにする。

AX の自己改善ループは試験を tests/ax_generated/<ID>/ に書き、根から pytest を走らせる。
backend/tests/conftest.py の fixture と、backend の app パッケージをそのまま使えるようにする。
"""
import importlib.util
import pathlib
import sys

_BACKEND = pathlib.Path(__file__).resolve().parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

_spec = importlib.util.spec_from_file_location("gacha3_backend_conftest", _BACKEND / "tests" / "conftest.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
