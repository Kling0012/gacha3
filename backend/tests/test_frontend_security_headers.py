"""アプリの HTML に枠に入れられないようにする頭書きの検証（#453）。

backend の SecurityHeadersMiddleware は /api と /c にしか付かないため、
アプリの HTML（index.html）と静的ファイルは frontend/nginx.conf の
location 単位で頭書きを付け、Dev（vite）は server.headers で同じ物を付ける。

nginx は location 固有の add_header を持つ location では server 段の物を
継承しないため、server 段に置くと静的ファイルで頭書きが消え、置かないと
/api・/c では backend 分と二重になる。server 段に無いことをここで固定する。
"""
import pathlib
import re

import pytest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]

HEADERS = [
    ("X-Frame-Options", "DENY"),
    ("Content-Security-Policy", "frame-ancestors 'none'"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
]

NGINX_CONF = PROJECT_ROOT / "frontend" / "nginx.conf"
PON_APP_NGINX_CONF = PROJECT_ROOT / "deploy" / "pon-app" / "nginx" / "default.conf"
NGINX_CONFS = [NGINX_CONF, PON_APP_NGINX_CONF]
NGINX_CONF_IDS = [str(p.relative_to(PROJECT_ROOT)) for p in NGINX_CONFS]
VITE_CONFIG = PROJECT_ROOT / "frontend" / "vite.config.ts"


def _block(text: str, opener: str) -> str:
    """opener を含む行以降の { … } ブロックの中身（括弧の対応で切る）。"""
    start = text.index("{", text.index(opener))
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i]
    raise AssertionError(f"閉じていないブロック: {opener}")


def _nginx_location(nginx_conf: pathlib.Path, opener: str) -> str:
    return _block(nginx_conf.read_text(encoding="utf-8"), opener)


def _assert_header_with_always(body: str, name: str, value: str) -> None:
    """add_header の行に名前・値（引用符の有無は問わない）・always があること。"""
    lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("add_header")]
    assert any(
        ln.startswith(f"add_header {name} ") and value in ln and ln.endswith("always;")
        for ln in lines
    ), f"add_header {name} … always; が無い"


def _server_level_of_nginx_conf(nginx_conf: pathlib.Path) -> str:
    """server 段の本体から location ブロックを取り除いた物（server 直下の残り）。"""
    body = _block(nginx_conf.read_text(encoding="utf-8"), "server {")
    out, i = [], 0
    pattern = re.compile(r"^\s*location [^{]*\{", re.M)
    while True:
        m = pattern.search(body, i)
        if not m:
            out.append(body[i:])
            return "".join(out)
        depth = 0
        for j in range(m.end() - 1, len(body)):
            if body[j] == "{":
                depth += 1
            elif body[j] == "}":
                depth -= 1
                if depth == 0:
                    out.append(body[i : m.start()])
                    i = j + 1
                    break
        else:
            raise AssertionError("閉じていない location ブロック")


@pytest.mark.parametrize("nginx_conf", NGINX_CONFS, ids=NGINX_CONF_IDS)
def test_spa_location_has_all_four_headers_with_always(nginx_conf: pathlib.Path):
    """location /（SPA の index.html）に 4 つが always 付きで並ぶこと。"""
    body = _nginx_location(nginx_conf, "location / {")
    for name, value in HEADERS:
        _assert_header_with_always(body, name, value)


@pytest.mark.parametrize("nginx_conf", NGINX_CONFS, ids=NGINX_CONF_IDS)
def test_static_location_has_all_four_headers_with_always(nginx_conf: pathlib.Path):
    """静的ファイルの location に 4 つが always 付きで並ぶこと（継承されないため）。"""
    body = _nginx_location(nginx_conf, "location ~*")
    for name, value in HEADERS:
        _assert_header_with_always(body, name, value)


@pytest.mark.parametrize("nginx_conf", NGINX_CONFS, ids=NGINX_CONF_IDS)
def test_server_level_has_none_of_the_headers(nginx_conf: pathlib.Path):
    """server 段には頭書きが無いこと（/api・/c で backend 分と二重になるのを避ける）。"""
    server_level = _server_level_of_nginx_conf(nginx_conf)
    for name, _value in HEADERS:
        assert f"add_header {name}" not in server_level


def test_pon_app_server_tokens_off():
    """deploy/pon-app/nginx/default.conf の server 段で server_tokens off が設定されていること。"""
    server_level = _server_level_of_nginx_conf(PON_APP_NGINX_CONF)
    assert any(ln.strip() == "server_tokens off;" for ln in server_level.splitlines())


def test_vite_dev_server_headers_match():
    """vite.config.ts の server.headers に同じ 4 つがあること（Dev の HTML 用）。"""
    server = _block(VITE_CONFIG.read_text(encoding="utf-8"), "server:")
    assert "headers:" in server
    for name, value in HEADERS:
        assert f"'{name}':" in server
        assert value in server
