"""アプリの HTML を出す段（nginx / Caddy）が、枠に入れられないようにする頭書きを付けるか。

報告: `SecurityHeadersMiddleware` は中継した `/api` と `/c` の応答にしか付かず、
HTML と静的ファイルをそのまま返す nginx には付いていない。nginx は location が
自分の `add_header` を持つと server 段の `add_header` を捨てるため、静的ファイルの
location にも同じ頭書きが要る。
"""
from pathlib import Path

from _nginx_config import caddyfile_block, effective_headers, parse_file, server_for

REPO = Path(__file__).resolve().parents[3]
NGINX_CONF = REPO / "frontend" / "nginx.conf"
PON_NGINX_CONF = REPO / "deploy" / "pon" / "nginx.conf"
DEPLOY_DOC = REPO / "DEPLOY.md"

FRAME_HEADERS = ("x-frame-options", "content-security-policy")


def _headers_for(config_path: Path, request_path: str, status: int = 200):
    return effective_headers(server_for(parse_file(config_path)), request_path, status)


def test_app_root_sets_x_frame_options_deny():
    headers = _headers_for(NGINX_CONF, "/")
    assert headers.get("x-frame-options", "").upper() == "DENY", (
        "アプリの HTML（/）に X-Frame-Options: DENY が付いていません"
    )


def test_app_root_sets_frame_ancestors_none():
    headers = _headers_for(NGINX_CONF, "/")
    csp = headers.get("content-security-policy", "")
    assert "frame-ancestors 'none'" in csp, (
        "アプリの HTML（/）に Content-Security-Policy の frame-ancestors 'none' が付いていません"
    )


def test_app_root_sets_nosniff():
    headers = _headers_for(NGINX_CONF, "/")
    assert headers.get("x-content-type-options", "").lower() == "nosniff", (
        "アプリの HTML（/）に X-Content-Type-Options: nosniff が付いていません"
    )


def test_app_root_sets_referrer_policy():
    headers = _headers_for(NGINX_CONF, "/")
    assert headers.get("referrer-policy", "").lower() == "strict-origin-when-cross-origin", (
        "アプリの HTML（/）に Referrer-Policy が付いていません"
    )


def test_static_file_keeps_frame_protection_despite_own_add_header():
    # 静的ファイルの location は Cache-Control の add_header を持つ。nginx は
    # その場合 server 段の add_header を捨てるので、同じ頭書きを location にも要る。
    headers = _headers_for(NGINX_CONF, "/assets/index-abc123.js")
    assert headers.get("x-frame-options", "").upper() == "DENY", (
        "静的ファイルの応答で server 段の X-Frame-Options が落ちています"
    )
    assert "frame-ancestors 'none'" in headers.get("content-security-policy", ""), (
        "静的ファイルの応答で server 段の frame-ancestors が落ちています"
    )


def test_static_file_sets_nosniff():
    headers = _headers_for(NGINX_CONF, "/assets/index-abc123.js")
    assert headers.get("x-content-type-options", "").lower() == "nosniff", (
        "静的ファイルの応答で server 段の X-Content-Type-Options が落ちています"
    )


def test_static_file_sets_referrer_policy():
    headers = _headers_for(NGINX_CONF, "/assets/index-abc123.js")
    assert headers.get("referrer-policy", "").lower() == "strict-origin-when-cross-origin", (
        "静的ファイルの応答で server 段の Referrer-Policy が落ちています"
    )


def test_missing_static_file_still_gets_frame_protection_with_always():
    # always が無いと 404 では add_header が付かない。404 でも枠に入れられないこと。
    headers = _headers_for(NGINX_CONF, "/assets/missing.js", status=404)
    assert headers.get("x-frame-options", "").upper() == "DENY", (
        "404 の静的ファイルの応答に X-Frame-Options が付いていません（always が要ります）"
    )


def test_static_file_keeps_cache_control_immutable():
    # 頭書きを足しても、今ある 1 年のキャッシュ指定を落とさないこと。
    headers = _headers_for(NGINX_CONF, "/assets/index-abc123.js")
    assert "immutable" in headers.get("cache-control", "").lower(), (
        "静的ファイルの Cache-Control: public, immutable が失われています"
    )


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


def _caddy_header_values(block: str, header_name: str):
    """Caddyfile の header 指定（1 行の形と header { } の形の両方）から値を集める。"""
    values = []
    in_block = False
    for raw in block.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if in_block:
            if line == "}":
                in_block = False
                continue
            parts = line.split(None, 1)
            if parts and parts[0].lower() == header_name.lower():
                values.append(_unquote(parts[1] if len(parts) > 1 else ""))
            continue
        parts = line.split(None, 1)
        if parts and parts[0].lower() == "header":
            rest = parts[1] if len(parts) > 1 else ""
            if rest.strip() == "{":
                in_block = True
                continue
            sub = rest.split(None, 1)
            if sub and sub[0].lower() == header_name.lower():
                values.append(_unquote(sub[1] if len(sub) > 1 else ""))
    return values


def test_caddy_sets_frame_protection_and_nosniff():
    block = caddyfile_block(DEPLOY_DOC.read_text(encoding="utf-8"))
    assert any(v.upper() == "DENY" for v in _caddy_header_values(block, "X-Frame-Options")), (
        "DEPLOY.md の Caddyfile に X-Frame-Options: DENY がありません"
    )
    assert any("frame-ancestors 'none'" in v for v in _caddy_header_values(block, "Content-Security-Policy")), (
        "DEPLOY.md の Caddyfile に Content-Security-Policy の frame-ancestors 'none' がありません"
    )
    assert any(v.lower() == "nosniff" for v in _caddy_header_values(block, "X-Content-Type-Options")), (
        "DEPLOY.md の Caddyfile に X-Content-Type-Options: nosniff がありません"
    )
    assert any(v.lower() == "strict-origin-when-cross-origin" for v in _caddy_header_values(block, "Referrer-Policy")), (
        "DEPLOY.md の Caddyfile に Referrer-Policy がありません"
    )


def test_pon_static_file_keeps_server_level_headers():
    # pon の nginx は server 段に nosniff と Referrer-Policy を置いているが、
    # /assets/ の location が Cache-Control の add_header を持つため落ちる。
    headers = _headers_for(PON_NGINX_CONF, "/assets/index-abc123.js")
    assert headers.get("x-content-type-options", "").lower() == "nosniff", (
        "pon の静的ファイルの応答で nosniff が落ちています"
    )
    assert headers.get("referrer-policy", "").lower() == "strict-origin-when-cross-origin", (
        "pon の静的ファイルの応答で Referrer-Policy が落ちています"
    )


def test_pon_sets_frame_protection_on_html_and_static():
    for request_path in ("/", "/assets/index-abc123.js"):
        headers = _headers_for(PON_NGINX_CONF, request_path)
        assert headers.get("x-frame-options", "").upper() == "DENY", (
            f"pon の {request_path} に X-Frame-Options: DENY が付いていません"
        )
        assert "frame-ancestors 'none'" in headers.get("content-security-policy", ""), (
            f"pon の {request_path} に frame-ancestors 'none' が付いていません"
        )
