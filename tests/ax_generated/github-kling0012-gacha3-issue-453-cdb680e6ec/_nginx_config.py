"""nginx の設定を読み、要求の経路ごとに実際に付く add_header を求める小さな評価器。

nginx は「選ばれた location が 1 つでも add_header を持つと、server 段の
add_header を全部捨てる」という継承の規則を持つ。この規則をそのまま写して、
設定ファイルの見た目ではなく、応答に付く頭書きを確かめられるようにする。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class Directive:
    name: str
    args: List[str]
    children: Optional[List["Directive"]] = field(default=None)


def _tokenize(text: str):
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if c == "#":
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if c in "{};":
            yield c
            i += 1
            continue
        if c == '"':
            j = i + 1
            buf: List[str] = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                if text[j] == '"':
                    break
                buf.append(text[j])
                j += 1
            yield "".join(buf)
            i = j + 1
            continue
        if c == "'":
            j = text.find("'", i + 1)
            if j < 0:
                j = n
            yield text[i + 1 : j]
            i = j + 1
            continue
        j = i
        while j < n and not text[j].isspace() and text[j] not in "{};\"'":
            j += 1
        yield text[i:j]
        i = j


def parse(text: str) -> List[Directive]:
    root: List[Directive] = []
    stack: List[List[Directive]] = [root]
    words: List[str] = []
    for token in _tokenize(text):
        if token == "{":
            node = Directive(words[0] if words else "", words[1:], [])
            stack[-1].append(node)
            stack.append(node.children)
            words = []
        elif token == "}":
            if len(stack) > 1:
                stack.pop()
            words = []
        elif token == ";":
            if words:
                stack[-1].append(Directive(words[0], words[1:], None))
            words = []
        else:
            words.append(token)
    return root


def parse_file(path: Path) -> List[Directive]:
    return parse(path.read_text(encoding="utf-8"))


def servers(tree: List[Directive]) -> List[Directive]:
    return [node for node in tree if node.name == "server"]


def _regex_matches(location: Directive, request_path: str) -> bool:
    if len(location.args) < 2:
        return False
    flags = re.IGNORECASE if location.args[0] == "~*" else 0
    try:
        return re.search(location.args[1], request_path, flags) is not None
    except re.error:
        return False


def select_location(server: Directive, request_path: str) -> Optional[Directive]:
    locations = [node for node in server.children or [] if node.name == "location"]

    for location in locations:
        if len(location.args) >= 2 and location.args[0] == "=" and location.args[1] == request_path:
            return location

    prefixes = [
        location
        for location in locations
        if location.args and location.args[0].startswith("/") and request_path.startswith(location.args[0])
    ]
    prefix = max(prefixes, key=lambda item: len(item.args[0])) if prefixes else None

    for location in locations:
        if location.args and location.args[0] in ("~", "~*") and _regex_matches(location, request_path):
            return location

    return prefix


def _add_headers(node: Directive) -> Dict[str, Tuple[str, bool]]:
    headers: Dict[str, Tuple[str, bool]] = {}
    for child in node.children or []:
        if child.name != "add_header" or not child.args:
            continue
        name = child.args[0]
        value = child.args[1] if len(child.args) > 1 else ""
        always = any(arg == "always" for arg in child.args[2:])
        headers[name.lower()] = (value, always)
    return headers


_DEFAULT_STATUSES = {200, 201, 204, 206, 301, 302, 303, 304, 307, 308}


def effective_headers(server: Directive, request_path: str, status: int = 200) -> Dict[str, str]:
    location = select_location(server, request_path)
    source = location if location is not None else server
    headers = _add_headers(source)
    if not headers:
        headers = _add_headers(server)
    applied: Dict[str, str] = {}
    for name, (value, always) in headers.items():
        if always or status in _DEFAULT_STATUSES:
            applied[name] = value
    return applied


def server_for(tree: List[Directive], port: str = "80") -> Directive:
    candidates = servers(tree)
    for server in candidates:
        if any(arg == port for arg in server.args):
            return server
    if not candidates:
        raise AssertionError("設定に server の段がありません")
    return candidates[0]


def caddyfile_block(doc_text: str) -> str:
    """DEPLOY.md に載っている Caddyfile の雛形を取り出す。"""
    marker = "`caddy/Caddyfile` の内容確認"
    start = doc_text.find(marker)
    if start < 0:
        raise AssertionError("DEPLOY.md に Caddyfile の雛形が見つかりません")
    fence_start = doc_text.find("```caddyfile", start)
    if fence_start < 0:
        fence_start = doc_text.find("```", start)
        if fence_start < 0:
            raise AssertionError("DEPLOY.md の Caddyfile の雛形がコードブロックになっていません")
    body_start = doc_text.find("\n", fence_start)
    fence_end = doc_text.find("```", body_start)
    if fence_end < 0:
        raise AssertionError("DEPLOY.md の Caddyfile のコードブロックが閉じていません")
    return doc_text[body_start + 1 : fence_end]
