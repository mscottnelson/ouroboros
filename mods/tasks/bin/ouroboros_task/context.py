"""How full each running agent's context is, and when it was compacted, read from its CLI's own session log (the one
revive.record_of finds). The tick notes it per terminal (note); graph.live puts it on the loop's nodes (load).

Claude Code's transcript (fields checked against real logs, Claude Code 2.x):
  - context used: the newest main-thread assistant line's message.usage, input_tokens + cache_creation_input_tokens +
    cache_read_input_tokens + output_tokens (the next prompt's size; core/chat-log.js reads it the same way).
    Sidechain lines (a helper's) and API errors (model "<synthetic>") are not the agent's own context.
  - a compaction: {"type":"system","subtype":"compact_boundary","timestamp":…,"compactMetadata":{"trigger":"auto"|
    "manual","preTokens":…,"postTokens":…}}; postTokens is the context until the next turn reports.
  - the window isn't in the log: 1M for a [1m] model (its argv's --model), or once a turn used more than 230K;
    else 200K. Real logs auto-compact a 200K session at 201-210K preTokens, a 1M one at 315-841K.
Codex's rollout (codex-rs protocol; event names checked in the 0.173 binary, token_count against real rollouts):
  - context used: event_msg token_count's info.last_token_usage.total_tokens; the window: info.model_context_window.
    Its rate_limits are plan usage and never read.
  - a compaction: a {"type":"compacted"} rollout item, followed by event_msg {"type":"context_compacted"} (the same
    one: counted once). Neither says whether it was automatic or /compact, so `how` is None."""
import json
import os

CLAUDE_WINDOW, CLAUDE_1M, PAST_200K = 200_000, 1_000_000, 230_000
CHUNK = 1 << 20
# a line is parsed only when it may matter: the rest of a long log is skipped without json.loads
WANT = (b'"usage"', b"compact", b'"token_count"')


def _ms(ts):
    from datetime import datetime
    try:
        return int(datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _line(s, d):
    t, p = d.get("type"), d.get("payload") if isinstance(d.get("payload"), dict) else {}
    if t == "assistant" and not d.get("isSidechain") and not d.get("isApiErrorMessage"):
        m = d.get("message") or {}
        u = m.get("usage") or {}
        used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        if m.get("model") != "<synthetic>" and used:
            s["used"], s["seen"], s["just"] = used, max(s.get("seen") or 0, used), False
    elif t == "system" and d.get("subtype") == "compact_boundary" and not d.get("isSidechain"):
        meta = d.get("compactMetadata") or {}
        s["compacted"].append({"at": _ms(d.get("timestamp")), "how": meta.get("trigger")})
        if meta.get("postTokens"):
            s["used"] = meta["postTokens"]
    elif t == "compacted":
        s["compacted"].append({"at": _ms(d.get("timestamp")), "how": None})
        s["just"] = True
    elif t == "event_msg" and p.get("type") == "context_compacted":
        if not s.get("just"):
            s["compacted"].append({"at": _ms(d.get("timestamp")), "how": None})
        s["just"] = False
    elif t == "event_msg" and p.get("type") == "token_count":
        i = p.get("info") or {}
        used = (i.get("last_token_usage") or {}).get("total_tokens")
        if used is not None:
            s["used"] = used
        if i.get("model_context_window"):
            s["window"] = i["model_context_window"]
        s["just"] = False


def read(log, model=None, cache=None):
    """{used, window, compacted: [{at, how}]} for the session log at `log`, or None when it can't be read. `cache`
    (a dict kept between calls) holds where each log was read up to, so a growing log is read only from there; a log
    that got shorter is read again from its start. `model`: the agent's --model, for Claude Code's window."""
    try:
        size = os.path.getsize(log)
    except (OSError, TypeError):
        return None
    c = (cache or {}).get(log)
    if not c or c.get("off", 0) > size:
        c = {"off": 0, "s": {"compacted": []}}
    s = c["s"]
    try:
        with open(log, "rb") as f:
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
                            _line(s, d)
    except OSError:
        return None
    if cache is not None:
        cache[log] = c
    window = s.get("window")
    if not window:  # Claude Code's
        big = "[1m]" in str(model or "").lower() or (s.get("seen") or 0) > PAST_200K
        window = CLAUDE_1M if big else CLAUDE_WINDOW
    return {"used": s.get("used") or 0, "window": window, "compacted": list(s["compacted"])}


def shape(c):
    """What a loop node carries: tokens to a 1% step of the window (so the graph moves only when the gauge would),
    how many compactions, and the last one's time and kind."""
    step = max(1, c["window"] // 100)
    out = {"used": c["used"] // step * step, "window": c["window"], "compactions": len(c["compacted"])}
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
    cache = old.get("logs") if isinstance(old.get("logs"), dict) else {}
    agents, logs = {}, {}
    for addr, rec in records.items():
        log = (rec or {}).get("log")
        c = read(log, _model(rec.get("argv")), cache) if log else None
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
