"""How full each running agent's context is, and when it was compacted, read from its CLI's own session log (the one
revive.record_of finds). The tick notes it per terminal (note); graph.live puts it on the loop's nodes (load).

Claude Code's transcript (fields checked against real logs, Claude Code 2.x):
  - context used: the newest main-thread assistant line's message.usage, input_tokens + cache_creation_input_tokens +
    cache_read_input_tokens + output_tokens (the next prompt's size; core/chat-log.js reads it the same way).
    Sidechain lines (a helper's) and API errors (model "<synthetic>") are not the agent's own context.
  - a compaction: {"type":"system","subtype":"compact_boundary","timestamp":…,"compactMetadata":{"trigger":"auto"|
    "manual",…}}. Its postTokens leaves out the system prompt and tools (the next turn reports far more), so the size
    is unknown until that turn.
  - the window isn't in the log, and the model id never says 1M: 1M when the agent's --model or a /model switch
    ("Set model to Opus 5.5 (1M context)", core/chat-log.js claudeSwitch) says 1M, or once a turn used more than
    200K; else unknown. Real logs auto-compact anywhere from 201K to 841K, so 200K is never a safe guess.
Codex's rollout (codex-rs protocol; event names checked in the 0.173 binary, token_count against real rollouts):
  - context used: event_msg token_count's info.last_token_usage.total_tokens; the window: info.model_context_window.
    Its rate_limits are plan usage and never read.
  - a compaction: a {"type":"compacted"} rollout item, with an event_msg {"type":"context_compacted"} beside it (the
    same one: the items are counted, the events only in a log with no items). Neither says whether it was automatic
    or /compact, so `how` is None.
"""
import json
import os
import re

CLAUDE_1M, PAST_200K = 1_000_000, 200_000
CHUNK = 1 << 20
# a line is parsed only when it may matter: the rest of a long log is skipped without json.loads
WANT = (b'"usage"', b"compact", b'"token_count"', b"Set model to", b'"session_meta"')


def _ms(ts):
    from datetime import datetime
    try:
        return int(datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _dict(v):
    return v if isinstance(v, dict) else {}


def _line(s, d):
    t, p = d.get("type"), _dict(d.get("payload"))
    m = _dict(d.get("message"))
    if t == "session_meta":
        s["codex"] = True
    elif t == "assistant" and not d.get("isSidechain") and not d.get("isApiErrorMessage"):
        u = _dict(m.get("usage"))
        used = sum(_num(u.get(k)) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        if m.get("model") != "<synthetic>" and used:
            s["used"], s["seen"] = used, max(s.get("seen") or 0, used)
    elif t == "user" and "Set model to" in str(m.get("content")):
        s["1m"] = bool(re.search(r"Set model to[^\n]*\b1M\b", str(m.get("content"))))
    elif t == "system" and d.get("subtype") == "compact_boundary" and not d.get("isSidechain"):
        how = _dict(d.get("compactMetadata")).get("trigger")
        s["compacted"].append({"at": _ms(d.get("timestamp")), "how": how if how in ("auto", "manual") else None})
        s["used"] = None
    elif t == "compacted":
        s["items"] = s.get("items", 0) + 1
        s["compacted"].append({"at": _ms(d.get("timestamp")), "how": None, "item": True})
        s["used"] = None
    elif t == "event_msg" and p.get("type") == "context_compacted":
        s["compacted"].append({"at": _ms(d.get("timestamp")), "how": None})
        s["used"] = None
    elif t == "event_msg" and p.get("type") == "token_count":
        s["codex"] = True
        i = _dict(p.get("info"))
        used = _dict(i.get("last_token_usage")).get("total_tokens")
        if _num(used):
            s["used"] = used
        if _num(i.get("model_context_window")):
            s["window"] = i["model_context_window"]


HEAD = 256


def read(log, model=None, cache=None):
    """{used, window, compacted: [{at, how}]} for the session log at `log`, or None when it can't be read. `cache`
    (a dict kept between calls) holds where each log was read up to, so a growing log is read only from there; a log
    that got shorter is read again from its start. `model`: the agent's --model, for Claude Code's window."""
    try:
        st = os.stat(log)
    except (OSError, TypeError, ValueError):
        return None
    c = (cache or {}).get(log)
    ok = isinstance(c, dict) and isinstance(c.get("off"), int) and isinstance(c.get("s"), dict) and isinstance(c["s"].get("compacted"), list)
    if not ok or c["off"] > st.st_size or c.get("ino") != st.st_ino:
        c = {"off": 0, "ino": st.st_ino, "s": {"compacted": []}}
    try:
        with open(log, "rb") as f:
            # a new file at the same path can get the old one's inode (Linux): its first bytes tell them apart
            head = f.read(HEAD).hex()
            if c["off"] and not head.startswith(c.get("head") or "\0"):
                c = {"off": 0, "ino": st.st_ino, "s": {"compacted": []}}
            c["head"] = head
            s = c["s"]
            f.seek(c["off"])
            rest = b""
            while True:
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                lines = (rest + chunk).split(b"\n")
                rest = lines.pop()
                for raw in lines:
                    c["off"] += len(raw) + 1
                    if any(w in raw for w in WANT):
                        try:
                            d = json.loads(raw)
                        except ValueError:
                            continue
                        if isinstance(d, dict):
                            try:
                                _line(s, d)
                            except (TypeError, ValueError, AttributeError):  # a line of a shape no CLI wrote yet
                                pass
    except OSError:
        return None
    if cache is not None:
        cache[log] = c
    window = s.get("window")
    if not window and not s.get("codex"):  # Claude Code's
        big = s.get("1m", "[1m]" in str(model or "").lower()) or (s.get("seen") or 0) > PAST_200K
        window = CLAUDE_1M if big else None
    seen = s["compacted"]
    if s.get("items"):  # Codex: its items, not the events beside them
        seen = [x for x in seen if x.get("item")]
    return {"used": s.get("used"), "window": window, "compacted": [{"at": x["at"], "how": x["how"]} for x in seen]}


def shape(c):
    """What a loop node carries: tokens to a 1% step of the window (so the graph moves only when the gauge would),
    how many compactions, and the last one's time and kind."""
    step = max(1, c["window"] // 100) if c["window"] else 1000
    out = {"compactions": len(c["compacted"])}
    if c["used"]:
        out["used"] = int(round(c["used"] / step) * step) if not c["window"] else int(c["used"] // step * step)
    if c["window"]:
        out["window"] = c["window"]
    if c["compacted"]:
        last = c["compacted"][-1]
        out["compacted_at"] = last["at"]
        if last["how"]:
            out["compacted_how"] = last["how"]
    return out


def _path():
    from .base import STORE
    return os.path.join(STORE, "context.json")


def _model(argv):
    argv = [str(a) for a in argv or []]
    for i, a in enumerate(argv):
        if a in ("--model", "-m") and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--model="):
            return a.split("=", 1)[1]
    return None


def note(records, path=None):
    """records: {address: its ouroboros.resume record (log, argv)} for this machine's running agents. Writes each one's
    shape() and where its log was read up to; agents no longer running are dropped."""
    path = path or _path()
    try:
        with open(path) as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    old = old if isinstance(old, dict) else {}
    cache = old.get("logs") if isinstance(old.get("logs"), dict) else {}
    agents, logs = {}, {}
    for addr, rec in records.items():
        log = (rec or {}).get("log")
        c = read(log, _model(rec.get("argv")), cache) if isinstance(log, str) else None
        if c:
            agents[addr], logs[log] = shape(c), cache[log]
    tmp = f"{path}.{os.getpid()}.tmp"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, "w") as f:
        json.dump({"agents": agents, "logs": logs}, f, separators=(",", ":"))
    os.replace(tmp, path)


def load(path=None):
    """{address: shape()} as the last note wrote it; {} when there is none."""
    try:
        with open(path or _path()) as f:
            a = json.load(f).get("agents")
        return a if isinstance(a, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}
