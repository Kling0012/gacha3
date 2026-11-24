"""Dev の確認用の偽の Stripe（2026-11-24）。本物には要求しない。標準ライブラリだけ、127.0.0.1 だけで待つ。

起動（Dev の app の入れ物の中）: python tools/fake_stripe.py 12111
backend の環境: STRIPE_API_BASE=http://127.0.0.1:12111/v1、STRIPE_SECRET_KEY・STRIPE_PRICE_300/500・STRIPE_WEBHOOK_SECRET は任意の偽の値。
Checkout は即座に subscription を作り、url は FAKE_RETURN（既定 /plan?checkout=done）を返す。Webhook は送らない（確認の台本が署名して送る）。
GET /_last で最後に作った subscription を返す。
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl

S = {"n": 0, "subs": {}, "last": None}


def form(body: bytes) -> dict:
    return dict(parse_qsl(body.decode()))


class H(BaseHTTPRequestHandler):
    def _out(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/_last":
            return self._out(200, S["subs"].get(S["last"]) or {})
        if self.path.startswith("/v1/subscriptions/"):
            s = S["subs"].get(self.path.split("/")[3])
            return self._out(200 if s else 404, s or {"error": {"message": "no such subscription"}})
        self._out(404, {"error": {"message": "not found"}})

    def do_POST(self):
        d = form(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        S["n"] += 1
        if self.path == "/v1/customers":
            return self._out(200, {"id": f"cus_fake{S['n']}"})
        if self.path == "/v1/checkout/sessions":
            sid = f"sub_fake{S['n']}"
            S["subs"][sid] = {"id": sid, "customer": d.get("customer"), "status": "active", "cancel_at_period_end": False,
                              "current_period_end": int(time.time()) + 30 * 86400,
                              "metadata": {"user_id": d.get("subscription_data[metadata][user_id]")},
                              "items": {"data": [{"id": "si_fake", "price": {"id": d.get("line_items[0][price]")}}]}}
            S["last"] = sid
            return self._out(200, {"id": f"cs_fake{S['n']}", "url": d.get("success_url") or os.environ.get("FAKE_RETURN", "/plan?checkout=done")})
        if self.path.startswith("/v1/subscriptions/"):
            s = S["subs"].get(self.path.split("/")[3])
            if not s:
                return self._out(404, {"error": {"message": "no such subscription"}})
            if "items[0][price]" in d:
                s["items"]["data"][0]["price"]["id"] = d["items[0][price]"]
            if "trial_end" in d:
                s["current_period_end"], s["status"] = int(d["trial_end"]), "trialing"
            if "cancel_at_period_end" in d:
                s["cancel_at_period_end"] = d["cancel_at_period_end"] == "true"
            return self._out(200, s)
        if self.path == "/v1/billing_portal/sessions":
            return self._out(200, {"url": d.get("return_url", "/plan")})
        self._out(404, {"error": {"message": "not found"}})


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 12111), H).serve_forever()
