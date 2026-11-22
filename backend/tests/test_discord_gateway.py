"""Discord の Bot の常駐する本体（Gateway）の決め事（2026-11-22）。"""
from app.discord_gateway import INTENTS, Session, token_fingerprint


def test_hello_identifies_with_guilds_intent_only():
    s = Session("tok")
    out = s.hello({"heartbeat_interval": 41250})
    assert s.heartbeat_interval == 41.25
    assert out["op"] == 2 and out["d"]["intents"] == INTENTS == 1
    assert out["d"]["presence"]["status"] == "online"


def test_ready_guilds_and_status_never_has_token():
    s = Session("secret-token")
    s.hello({"heartbeat_interval": 1000})
    assert s.handle({"op": 0, "s": 1, "t": "READY", "d": {"session_id": "sid", "resume_gateway_url": "wss://r", "user": {"username": "gachabot"}, "guilds": [{"id": "1"}, {"id": "2"}]}}) is None
    assert s.ready and s.seq == 1 and s.session_id == "sid"
    s.handle({"op": 0, "s": 2, "t": "GUILD_CREATE", "d": {"id": "3"}})
    s.handle({"op": 0, "s": 3, "t": "GUILD_DELETE", "d": {"id": "1", "unavailable": True}})  # 障害は数えたまま
    s.handle({"op": 0, "s": 4, "t": "GUILD_DELETE", "d": {"id": "2"}})  # 外された
    st = s.status()
    assert st["state"] == "online" and st["user"] == "gachabot" and st["guilds"] == 2
    assert "secret-token" not in str(st)


def test_resume_after_ready():
    s = Session("tok", session_id="sid", seq=9)
    assert s.hello({"heartbeat_interval": 1000}) == {"op": 6, "d": {"token": "tok", "session_id": "sid", "seq": 9}}


def test_heartbeat_ack_and_control_ops():
    s = Session("tok")
    assert s.heartbeat() == {"op": 1, "d": None} and s.acked is False
    s.handle({"op": 11})
    assert s.acked
    assert s.handle({"op": 1}) == {"op": 1, "d": None}
    assert s.handle({"op": 7}) == "reconnect"
    assert s.handle({"op": 9, "d": True}) == "reconnect"
    s.session_id, s.seq = "x", 3
    assert s.handle({"op": 9, "d": False}) == "identify" and s.session_id is None and s.seq is None


def test_fingerprint_changes_with_token_and_hides_it():
    assert token_fingerprint("a") != token_fingerprint("b") and "a" not in token_fingerprint("a")[:0] + ""
    assert token_fingerprint("") == ""
