"""URL に NUL 文字（%00）が入った要求を、DB に問い合わせる前に断る（#519）。

PostgreSQL の文字列には NUL を入れられず、トークンなどで引くと 500 になるため。
パスに入っていれば 404、問い合わせの引数に入っていれば 400 を返す。
"""
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

NOT_FOUND = "見つかりません"
BAD_CHAR = "使えない文字が入っています"


class RejectNulMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            if "\x00" in scope.get("path", ""):
                await JSONResponse({"detail": NOT_FOUND}, status_code=404)(scope, receive, send)
                return
            qs = scope.get("query_string", b"")
            if b"\x00" in qs or b"%00" in qs:
                await JSONResponse({"detail": BAD_CHAR}, status_code=400)(scope, receive, send)
                return
        await self.app(scope, receive, send)
