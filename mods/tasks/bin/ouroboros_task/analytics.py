"""Personal analytics: a record, on this machine only, of how the person uses Ouroboros, for them and their agents.

The promise is the feature: nothing here ever leaves the person's machines. It records events and timings, never
content (no message text, prompts, titles, secrets or file contents: `clean` keeps only the fields named in FIELDS,
and only numbers, true/false or short id-like words). It reads and writes files in this machine's own data folder,
`analytics/` (layout.py), and nothing else: no network, no third party. Reading the person's other machines goes
over herdr-core's own links to them (`hc exec`, as every `ouroboros-task --on` does), never anywhere else.
test/test_analytics.py checks all of it. The service writes the app's own events with core/analytics.js, the same
rules in JavaScript (the test checks they agree).

One file per day, `YYYY-MM-DD.jsonl`, one event a line: {"t": ms, "e": name, ...fields}. Days older than KEEP_DAYS
fold into one small `rollup-YYYY-MM.json` per month (counts and summed timings), and rollups older than KEEP_MONTHS
go. A day's file stops growing at DAY_MAX. Off (Settings › Personal analytics) records nothing at all.
"""
import functools
import glob
import json
import os
import re
import shutil
import subprocess
import time

from .base import WHERE

KEEP_DAYS = 90
KEEP_MONTHS = 24
DAY_MAX = 4 * 1024 * 1024

# Every event and what it means. The same list is EVENTS in core/analytics.js.
EVENTS = {
    "app.opened": "the app opened on a device (device: phone, tablet or desktop)",
    "app.link_lost": "the app lost its link to the service",
    "message.sent": "a message sent to a chat (how: typed, dictated, bubble or talk)",
    "message.failed": "a message that didn't go through",
    "question.answered": "an agent's question answered (how: pick, typed or talk)",
    "task.added": "a task added",
    "task.started": "a task's agent started (waited_ms: from added to started; archetype: which one it started as, and its version)",
    "task.ready": "a task said it is ready for review (worked_ms: from started)",
    "task.sent_back": "a ready task sent back to work with feedback (wait_ms: how long it sat in Ready)",
    "task.done": "a task marked as done (wait_ms: how long it sat in Ready; merged; tokens_in, tokens_out: its agents' own session logs)",
    "task.reopened": "a done task opened again",
    "task.stopped": "a task's agent stopped (by: you, error or limit)",
    "task.carried_on": "a stopped task's agent carried on (blocked_ms: how long it was stopped)",
    "task.needs_you": "a task needed the person",
    "task.needs_answered": "a task's Needs you cleared (wait_ms: how long it waited)",
    "task.removed": "a task deleted",
    "review.done": "a review round recorded on a task",
    "checks.failed": "a task's merge failed or its checks were red",
    "schedule.ran": "a schedule added its task",
    "schedule.failed": "a schedule's run failed",
    "settings.changed": "a setting changed (key: which one, never its value)",
    "ouroboros.updated": "Ouroboros updated on a machine",
    "analytics.on": "personal analytics switched on",
    "context.injected": "words a context hook added to an agent's context (hook: its event; rule: which one, or bearings; session; n: characters)",
}

# The only fields an event may carry: numbers, true/false and short id-like words. Same as FIELDS in core/analytics.js.
FIELDS = {
    "task", "space", "machine", "chat", "agent", "model", "effort", "how", "device", "by", "mode", "key", "kind",
    "merged", "auto", "n", "ms", "wait_ms", "worked_ms", "waited_ms", "blocked_ms", "round", "version", "archetype",
    "archetype_version", "hook", "rule", "session", "tokens_in", "tokens_out", "routed",
}
# fields whose words are one of a few, so nothing else fits there
CHOICES = {
    "how": {"typed", "dictated", "bubble", "talk", "pick"},
    "device": {"phone", "tablet", "desktop"},
    "by": {"you", "error", "limit"},
    "routed": {"top", "next"},
}
WORD = re.compile(r"^[A-Za-z0-9_.:@/\[\]-]{1,80}$")
DAY = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")
ROLLUP = re.compile(r"^rollup-(\d{4}-\d{2})\.json$")


def folder():
    # a throwaway task store (tests, tries) keeps its record beside it, never in the real data folder
    if os.environ.get("OUROBOROS_ANALYTICS_DIR"):
        return os.environ["OUROBOROS_ANALYTICS_DIR"]
    if os.environ.get("OUROBOROS_TASK_STORE"):
        return os.path.join(os.environ["OUROBOROS_TASK_STORE"], ".analytics")
    return WHERE.path("analytics")


def settings_file():
    return os.environ.get("OUROBOROS_TASK_SETTINGS") or WHERE.path("settings")


def is_on():
    """On unless the person switched it off (settings.json everywhere.analytics_off, which reaches every machine)."""
    try:
        with open(settings_file()) as f:
            return not ((json.load(f) or {}).get("everywhere") or {}).get("analytics_off")
    except (OSError, ValueError, AttributeError):
        return True


def clean(fields):
    """Only the allowed fields, each a number, true/false or a short id-like word (never text)."""
    out = {}
    for k, v in (fields or {}).items():
        if k not in FIELDS or v is None:
            continue
        if isinstance(v, bool):
            out[k] = v
        elif isinstance(v, (int, float)) and v == v and abs(v) < 1e15:
            out[k] = round(v) if k.endswith("ms") else v
        elif isinstance(v, str) and WORD.match(v) and (k not in CHOICES or v in CHOICES[k]):
            out[k] = v
    return out


def day_of(ms):
    return time.strftime("%Y-%m-%d", time.localtime(ms / 1000))


def record(event, at=None, **fields):
    """Append one event. Never raises: analytics must never get in the way of the work."""
    try:
        if event not in EVENTS or not is_on():
            return False
        t = int(at if at is not None else time.time() * 1000)
        line = json.dumps({"t": t, "e": event, **clean(fields)}, separators=(",", ":")) + "\n"
        d = folder()
        os.makedirs(d, mode=0o700, exist_ok=True)
        p = os.path.join(d, day_of(t) + ".jsonl")
        try:
            if os.path.getsize(p) > DAY_MAX:
                return False
        except OSError:
            pass
        fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
        roll()
        return True
    except Exception:
        return False


def roll(now_ms=None):
    """Once a day: days older than KEEP_DAYS fold into their month's rollup; rollups older than KEEP_MONTHS go."""
    d = folder()
    now_ms = now_ms or time.time() * 1000
    today = day_of(now_ms)
    mark = os.path.join(d, ".rolled")
    try:
        with open(mark) as f:
            if f.read().strip() == today:
                return
    except OSError:
        pass
    cut = day_of(now_ms - KEEP_DAYS * 86400_000)
    month_cut = time.strftime("%Y-%m", time.localtime(now_ms / 1000 - KEEP_MONTHS * 31 * 86400))
    for name in sorted(os.listdir(d)):
        m = DAY.match(name)
        if m and m.group(1) < cut:
            fold(os.path.join(d, name), os.path.join(d, f"rollup-{m.group(1)[:7]}.json"))
        r = ROLLUP.match(name)
        if r and r.group(1) < month_cut:
            os.remove(os.path.join(d, name))
    with open(mark, "w") as f:
        f.write(today)


def fold(day_path, rollup_path):
    try:
        with open(rollup_path) as f:
            r = json.load(f)
    except (OSError, ValueError):
        r = {}
    counts, sums = r.setdefault("counts", {}), r.setdefault("sums", {})
    for ev in read_file(day_path):
        e = ev["e"]
        counts[e] = counts.get(e, 0) + 1
        for k, v in ev.items():
            if k.endswith("ms") and isinstance(v, (int, float)):
                sums[f"{e}.{k}"] = sums.get(f"{e}.{k}", 0) + v
    r.setdefault("days", [])
    r["days"] = sorted(set(r["days"]) | {os.path.basename(day_path)[:10]})
    tmp = rollup_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(r, f, separators=(",", ":"))
    os.replace(tmp, rollup_path)
    os.remove(day_path)


def read_file(p):
    out = []
    try:
        with open(p) as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and isinstance(ev.get("t"), (int, float)) and ev.get("e") in EVENTS:
                    out.append({"t": ev["t"], "e": ev["e"], **clean(ev)})
    except OSError:
        pass
    return out


def events(days, now_ms=None):
    """This machine's events of the last `days` days, oldest first."""
    now_ms = now_ms or time.time() * 1000
    since = now_ms - days * 86400_000
    d = folder()
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return []
    first = day_of(since)
    out = []
    for name in names:
        m = DAY.match(name)
        if m and m.group(1) >= first:
            out += [e for e in read_file(os.path.join(d, name)) if e["t"] >= since]
    return sorted(out, key=lambda e: e["t"])


def files():
    d = folder()
    try:
        return [os.path.join(d, n) for n in sorted(os.listdir(d)) if DAY.match(n) or ROLLUP.match(n)]
    except OSError:
        return []


def delete():
    """Everything stored here, gone: the folder itself."""
    d = folder()
    had = os.path.isdir(d)
    shutil.rmtree(d, ignore_errors=True)
    return had and not os.path.exists(d)


# ---- reading it: numbers and plain words -------------------------------------------------------------------------

def stat(values):
    v = sorted(x for x in values if isinstance(x, (int, float)))
    if not v:
        return None
    return {"n": len(v), "avg_ms": round(sum(v) / len(v)), "median_ms": round(v[len(v) // 2])}


def summary(evs, days, machines=None):
    """The main numbers for a period, from events (each may carry "machine")."""
    def of(name):
        return [e for e in evs if e["e"] == name]

    def count_by(rows, key):
        out = {}
        for e in rows:
            if e.get(key) is not None:
                out[str(e[key])] = out.get(str(e[key]), 0) + 1
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    sent = of("message.sent")
    agents = {}
    for e in of("task.ready"):
        k = "/".join(str(e.get(x) or "?") for x in ("agent", "model", "effort"))
        a = agents.setdefault(k, {"agent": e.get("agent"), "model": e.get("model"), "effort": e.get("effort"), "tasks": 0, "worked": []})
        a["tasks"] += 1
        a["worked"].append(e.get("worked_ms"))
    out = {
        "days": days,
        "events": len(evs),
        "machines": machines or sorted({e.get("machine") for e in evs if e.get("machine")}),
        "app": {"opened": len(of("app.opened")), "devices": count_by(of("app.opened"), "device")},
        "messages": {"sent": len(sent), "how": count_by(sent, "how"), "chats": dict(list(count_by(sent, "chat").items())[:5]),
                     "failed": len(of("message.failed"))},
        "questions": {"answered": len(of("question.answered")), "how": count_by(of("question.answered"), "how")},
        "tasks": {k: len(of(f"task.{k}")) for k in ("added", "started", "ready", "sent_back", "done", "reopened", "removed")},
        "stopped": count_by(of("task.stopped"), "by"),
        "waits": {
            "ready_for_review": stat([e.get("wait_ms") for e in of("task.done") + of("task.sent_back")]),
            "needs_you": stat([e.get("wait_ms") for e in of("task.needs_answered")]),
            "blocked": stat([e.get("blocked_ms") for e in of("task.carried_on")]),
            "before_start": stat([e.get("waited_ms") for e in of("task.started")]),
            "working": stat([e.get("worked_ms") for e in of("task.ready")]),
        },
        "agents": sorted(({**{k: v for k, v in a.items() if k != "worked"}, "worked": stat(a["worked"])} for a in agents.values()),
                         key=lambda a: -a["tasks"]),
        "reviews": len(of("review.done")),
        "checks_failed": len(of("checks.failed")),
        "schedules": {"ran": len(of("schedule.ran")), "failed": len(of("schedule.failed"))},
        "settings_changed": count_by(of("settings.changed"), "key"),
        "updates": len(of("ouroboros.updated")),
        "errors": {"send_failed": len(of("message.failed")), "link_lost": len(of("app.link_lost"))},
        "spaces": dict(list(count_by(of("task.added"), "space").items())[:5]),
    }
    out["text"] = words(out)
    return out


def took(ms):
    if ms is None:
        return "-"
    m = ms / 60000
    return f"{round(m)} min" if m < 90 else f"{m / 60:.1f} h" if m < 48 * 60 else f"{m / 1440:.1f} days"


def words(s):
    """A short plain summary of the numbers."""
    d = s["days"]
    period = "today" if d <= 1 else "this week" if d <= 7 else "this month" if d <= 31 else f"the last {d} days"
    if not s["events"]:
        return f"Nothing recorded {period} yet."
    m, t, w = s["messages"], s["tasks"], s["waits"]
    lines = [f"{period.capitalize()}: the app opened {s['app']['opened']} times"
             + (f" ({', '.join(f'{v} {k}' for k, v in s['app']['devices'].items())})" if s["app"]["devices"] else "") + "."]
    if m["sent"]:
        lines.append(f"{m['sent']} messages sent: " + ", ".join(f"{v} {k}" for k, v in m["how"].items()) + ".")
    lines.append(f"Tasks: {t['added']} added, {t['done']} done, {t['sent_back']} sent back, {t['reopened']} reopened.")
    if w["ready_for_review"]:
        lines.append(f"Tasks waited on you at Ready for review {took(w['ready_for_review']['avg_ms'])} on average "
                     f"(median {took(w['ready_for_review']['median_ms'])}).")
    if w["needs_you"]:
        lines.append(f"Needs you was answered after {took(w['needs_you']['avg_ms'])} on average.")
    if w["blocked"]:
        lines.append(f"Stopped agents sat {took(w['blocked']['avg_ms'])} on average before carrying on.")
    if s["questions"]["answered"]:
        lines.append(f"{s['questions']['answered']} agent questions answered.")
    if s["agents"]:
        a = s["agents"][0]
        lines.append(f"Most used for tasks: {a['agent']} {a['model'] or ''} {a['effort'] or ''}".rstrip() + f" ({a['tasks']} tasks).")
    if s["errors"]["send_failed"] or s["errors"]["link_lost"]:
        lines.append(f"Problems: {s['errors']['send_failed']} failed sends, {s['errors']['link_lost']} lost connections.")
    return "\n".join(lines)


# ---- what a task's changes say: one place, where a task list is saved (store.Store.save) ------------------------

def _snap(t):
    return {"state": t.get("state"), "stopped_by": t.get("stopped_by"), "stopped_at": t.get("stopped_at"), "attention": bool(t.get("attention")),
            "reviews": len(t.get("reviews") or []), "merge_failed": bool(t.get("merge_failed"))}


def snapshot(tasks):
    return {t.get("id"): _snap(t) for t in tasks or [] if isinstance(t, dict)}


def _ran_on(t):
    """The agent, model and effort its last agent started on (5.5: a default pick is ranked too)."""
    from .settings import agent_key, argv_model
    argv = next((a["argv"] for a in reversed(t.get("agents") or []) if isinstance(a, dict) and isinstance(a.get("argv"), list) and a["argv"]), None)
    if not argv:
        return {"agent": None, "model": None, "effort": None}
    model, effort = argv_model([str(x) for x in argv])
    return {"agent": agent_key([str(argv[0])]), "model": model, "effort": effort}


def changes(before, tasks, space_of=None, now_ms=None):
    """The events a saved task list says happened since `before` (snapshot()). Only ids and timings."""
    now_ms = now_ms or int(time.time() * 1000)
    out = []
    after = {t.get("id"): t for t in tasks or [] if isinstance(t, dict)}
    for i, t in after.items():
        was, now = before.get(i), _snap(t)
        base = {"task": t.get("ref") or (str(i) if i is not None else None), "space": t.get("space"), "mode": t.get("mode")}
        who = {**_ran_on(t), **{k: t[k] for k in ("agent", "model", "effort") if t.get(k)},
               "archetype": t.get("archetype"), "archetype_version": t.get("archetype_version"), "routed": t.get("routed")}
        if was is None:
            out.append(("task.added", {**base, "auto": bool(t.get("automation"))}))
            was = {"state": None, "stopped_by": None, "stopped_at": None, "attention": False, "reviews": 0, "merge_failed": False}
        a, b = was["state"], now["state"]
        if a != b:
            if b == "running" and a in (None, "todo", "queued"):
                out.append(("task.started", {**base, **who, "waited_ms": _since(t.get("created"), t.get("started"))}))
            elif b == "ready":
                out.append(("task.ready", {**base, **who, "worked_ms": _since(t.get("started"), t.get("ready_at") or now_ms)}))
            elif b == "running" and a == "ready":
                out.append(("task.sent_back", {**base, "wait_ms": _since(t.get("ready_at"), now_ms)}))
            elif b == "done":
                out.append(("task.done", {**base, **who, **task_tokens(t), "merged": bool(t.get("merged")),
                                          "wait_ms": _since(t.get("ready_at"), t.get("done_at") or now_ms) if a == "ready" else None}))
            elif a == "done":
                out.append(("task.reopened", base))
        if now["stopped_by"] and not was["stopped_by"]:
            out.append(("task.stopped", {**base, "by": now["stopped_by"]}))
        elif was["stopped_by"] and not now["stopped_by"] and b == "running":
            out.append(("task.carried_on", {**base, "blocked_ms": _since(was.get("stopped_at"), now_ms)}))
        if now["attention"] and not was["attention"]:
            out.append(("task.needs_you", base))
        elif was["attention"] and not now["attention"]:
            out.append(("task.needs_answered", {**base, "wait_ms": None}))
        if now["reviews"] > was["reviews"]:
            out.append(("review.done", {**base, "round": now["reviews"]}))
        if now["merge_failed"] and not was["merge_failed"]:
            out.append(("checks.failed", base))
    for i in before:
        if i not in after:
            out.append(("task.removed", {"task": str(i)}))
    return out


# ---- tokens: each agent's own session log on this machine; no provider is asked ------------------------------------

def tokens_of(paths):
    """{"in", "out"} over Claude Code, Codex and pi session logs (and a Claude log's subagents), or None when none
    could be read. Each file counts once, and a Claude reply once by its id, which a resumed session's copy repeats.
    "in" counts cached input too, as each harness's usage reports it. Each line is read by its own shape."""
    files = []
    for path in [paths] if isinstance(paths, str) else paths:
        if isinstance(path, str):
            files += [path] + sorted(glob.glob(os.path.join(path[:-6] if path.endswith(".jsonl") else path, "subagents", "*.jsonl")))
    replies, tin, tout, found = {}, 0, 0, False
    for p in dict.fromkeys(os.path.realpath(f) for f in files):
        try:
            f = open(p, errors="replace")
        except OSError:
            continue
        found, codex = True, None
        with f:
            for line in f:
                if '"usage"' not in line and '"token_count"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                m = o.get("message") if isinstance(o, dict) else None
                u = m.get("usage") if isinstance(m, dict) else None
                if isinstance(u, dict) and "input_tokens" in u:  # Claude Code: one reply may span lines with one id
                    k = m.get("id") if isinstance(m.get("id"), str) else (p, len(replies))
                    replies[k] = (sum(_n(u.get(x)) for x in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                                  _n(u.get("output_tokens")))
                elif isinstance(u, dict) and "input" in u:  # pi: input excludes its cache reads and writes
                    tin += sum(_n(u.get(x)) for x in ("input", "cacheRead", "cacheWrite"))
                    tout += _n(u.get("output"))
                elif isinstance(o, dict) and isinstance(o.get("payload"), dict) and o["payload"].get("type") == "token_count":
                    info = o["payload"].get("info")  # Codex: a running total per rollout
                    total = info.get("total_token_usage") if isinstance(info, dict) else None
                    if isinstance(total, dict):
                        codex = (_n(total.get("input_tokens")), _n(total.get("output_tokens")))
        if codex:
            tin, tout = tin + codex[0], tout + codex[1]
    if not found:
        return None
    return {"in": tin + sum(i for i, _ in replies.values()), "out": tout + sum(o for _, o in replies.values())}


def _n(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


PI_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2})-(\d{2})-(\d{2})-(\d{3})Z_.*\.jsonl$")


def pi_logs(a, folder):
    """A pi agent's session logs: pi files them by folder and start time (its getDefaultSessionDir), and records
    neither on the agent's row, so take the ones in its folder that started while it ran."""
    import calendar
    at = a.get("at")
    if not isinstance(folder, str) or not isinstance(at, (int, float)):
        return []
    end = a.get("ended") if isinstance(a.get("ended"), (int, float)) else at + 86400000
    home = os.environ.get("PI_CODING_AGENT_DIR") or os.path.join(os.path.expanduser("~"), ".pi", "agent")
    d = os.path.join(home, "sessions", "--" + re.sub(r"[/\\:]", "-", re.sub(r"^[/\\]", "", folder)) + "--")
    out = []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        m = PI_FILE.match(name)
        if m:
            ms = calendar.timegm(time.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}", "%Y-%m-%d %H:%M:%S")) * 1000 + int(m.group(5))
            if at - 60000 <= ms <= end:
                out.append(os.path.join(d, name))
    return out


def task_logs(t):
    """Task `t`'s agents' session logs on this machine. Never raises."""
    logs = []
    for a in (t.get("agents") if isinstance(t, dict) else None) or []:
        try:
            if a.get("agent") == "pi":  # never a log another harness's search gave it
                logs += pi_logs(a, a.get("cwd") or t.get("worktree"))
            elif isinstance(a.get("log"), str):
                logs.append(a["log"])
            elif isinstance(a.get("session"), str) and a.get("agent") in ("claude", "codex"):
                from .sessions import log_by_session
                logs.append(log_by_session(a["agent"], a["session"]))
        except Exception:
            continue
    return [x for x in logs if isinstance(x, str)]


def task_tokens(t):
    """{"tokens_in", "tokens_out"} over task `t`'s agents' logs, or {} when none has one. Never raises."""
    try:
        n = tokens_of(task_logs(t))
    except Exception:
        n = None
    return {"tokens_in": n["in"], "tokens_out": n["out"]} if n else {}


def _since(a, b):
    return b - a if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b >= a else None


class Waits:
    """When a task's Needs you started, kept beside the record so its answer can say how long it waited."""

    @staticmethod
    def path():
        return os.path.join(folder(), ".needs.json")

    @classmethod
    def mark(cls, evs, now_ms):
        if not any(e in ("task.needs_you", "task.needs_answered") for e, _ in evs):
            return evs
        try:
            with open(cls.path()) as f:
                held = json.load(f)
        except (OSError, ValueError):
            held = {}
        for e, f in evs:
            k = f.get("task")
            if e == "task.needs_you" and k:
                held[k] = now_ms
            elif e == "task.needs_answered" and k in held:
                f["wait_ms"] = now_ms - held.pop(k)
        try:
            os.makedirs(folder(), mode=0o700, exist_ok=True)
            with open(cls.path(), "w") as f:
                json.dump(dict(list(held.items())[-500:]), f)
        except OSError:
            pass
        return evs


def saved(before, data):
    """A task list was saved: record what changed in it. Never raises."""
    try:
        if not is_on():
            return
        now_ms = int(time.time() * 1000)
        prefix = data.get("prefix")
        tasks = [dict(t, ref=f"{prefix}-{t.get('id')}" if prefix else t.get("id")) for t in data.get("tasks") or [] if isinstance(t, dict)]
        evs = changes(before, tasks, now_ms=now_ms)
        for e, f in Waits.mark(evs, now_ms):
            if e == "task.removed" and prefix:
                f["task"] = f"{prefix}-{f['task']}"
            record(e, at=now_ms, **f)
    except Exception:
        pass


# ---- the command: ouroboros-task analytics ----------------------------------------------------------------------------

PERIODS = {"day": 1, "week": 7, "month": 30}


def _others():
    """The person's other machines, over herdr-core's own links (their names only)."""
    from .machines import connected_machines
    try:
        return [m["name"] for m in connected_machines() if isinstance(m, dict) and m.get("name")]
    except Exception:
        return []


def _theirs(machine, argv, cmd="analytics", timeout=60):
    """ouroboros-task `cmd` on one of the person's own machines, over its herdr-core link: its JSON, or None."""
    from .cli import remote_run
    try:
        r = remote_run(machine, [cmd, *argv, "--here", "--json"], timeout=timeout)
        return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None


def cmd_analytics(args):
    days = PERIODS.get(args.period) if args.period else None
    days = days or max(1, min(int(args.days or 7), 3660))
    what = args.what or "show"
    here = "this machine"
    if what in ("on", "off"):
        p = settings_file()
        try:
            with open(p) as f:
                s = json.load(f)
        except (OSError, ValueError):
            s = {}
        e = s.setdefault("everywhere", {})
        if what == "off":
            e["analytics_off"] = True
        else:
            e.pop("analytics_off", None)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(s, f, indent=2)
        os.replace(tmp, p)
        if what == "on":
            record("analytics.on")
        out = {"on": what == "on"}
        print(json.dumps(out) if args.json else f"Personal analytics: {what}.")
        return 0
    others = [] if args.here else _others()
    if what == "delete":
        out = {"deleted": {here: delete() or not os.path.exists(folder())}}
        for m in others:
            r = _theirs(m, ["delete"])
            out["deleted"][m] = bool(r and all((r.get("deleted") or {}).values()))
        print(json.dumps(out) if args.json else "\n".join(f"{k}: {'deleted' if v else 'not reached, nothing deleted there'}" for k, v in out["deleted"].items()))
        return 0 if all(out["deleted"].values()) else 1
    evs = events(days)
    unreached = []
    for m in others:
        r = _theirs(m, ["raw", "--days", str(days)])
        if r is None:
            unreached.append(m)
            continue
        evs += [dict(e, machine=e.get("machine") or m) for e in r.get("events") or [] if isinstance(e, dict) and e.get("e") in EVENTS]
    evs.sort(key=lambda e: e["t"])
    if what in ("raw", "export"):
        out = {"days": days, "on": is_on(), "events": evs, "unreached": unreached, "meaning": EVENTS}
        if what == "export":
            out["exported_at"] = int(time.time() * 1000)
            out["promise"] = "Personal analytics stay on your machines: never sent to anyone, not to Ouroboros's makers either."
        if args.json or what == "export":
            print(json.dumps(out, separators=(",", ":")))
        else:
            for e in evs:
                print(time.strftime("%Y-%m-%d %H:%M", time.localtime(e["t"] / 1000)), e["e"],
                      " ".join(f"{k}={v}" for k, v in e.items() if k not in ("t", "e")))
        return 0
    s = summary(evs, days, machines=None)
    s["on"] = is_on()
    s["unreached"] = unreached
    print(json.dumps(s, separators=(",", ":")) if args.json else s["text"] + (f"\n(Not reached: {', '.join(unreached)}.)" if unreached else ""))
    return 0


# ---- outcomes: what bad work can't fake (docs/ouroboros.md, Measuring) ------------------------------------------

FOLLOW_UP_DAYS = 14
# a person's reaction as their agent reads it (core/send.js reactionLine), at a line's start in a user message
REACTION = re.compile(r'^<hc from="person" (reaction|reaction-removed)="([^"]+)" to=', re.M)


def outcomes(t, evs, folder, now_ms=None):
    """Task `t`'s outcomes: from its history (`evs`, the record's events), its agents' session logs, and the repo at
    `folder`. follow_up_fix and reverted are None when not known: no repo, not merged, or (a follow-up fix) its 14
    days aren't over. History older than KEEP_DAYS has folded into rollups and counts no more. Never raises."""
    t = t if isinstance(t, dict) else {}
    now_ms = now_ms or int(time.time() * 1000)
    ref = t.get("ref")
    mine = [e for e in evs or [] if ref and isinstance(e, dict) and e.get("task") == ref]
    n = lambda name: sum(e.get("e") == name for e in mine)
    rounds = [e.get("round") for e in mine if e.get("e") == "review.done" and isinstance(e.get("round"), int)]
    up, down = thumbs(task_logs(t))
    out = {"sent_back": n("task.sent_back"), "review_rounds": max(rounds or [0]), "reopened": n("task.reopened"),
           "follow_up_fix": None, "reverted": None, "thumbs_up": up, "thumbs_down": down}
    try:
        out.update(_git_outcomes(t, folder, now_ms))
    except Exception:
        pass
    return out


def _git(folder, *a, stdin=None):
    # never a fetch: a partial clone would fetch a missing blob from its remote
    r = subprocess.run(["git", "-C", folder, "-c", "core.quotePath=false", *a], input=stdin, capture_output=True, text=True,
                       timeout=60, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})
    return r.stdout if r.returncode == 0 else None


def _git_outcomes(t, folder, now_ms):
    start, own, base, at = t.get("start"), t.get("own"), t.get("base"), t.get("done_at")
    if not (isinstance(folder, str) and all(isinstance(x, str) and x for x in (start, own, base))):
        return {}
    if _git(folder, "merge-base", "--is-ancestor", own, base) is not None:
        # its own commits: the branch's first parents, without the base merged in mid-work
        work = set((_git(folder, "rev-list", "--first-parent", "--no-merges", f"{start}..{own}") or "").split())
        tip = own
        merges = {c[0] for c in (x.split() for x in (_git(folder, "rev-list", "--merges", "--parents", f"{own}..{base}") or "").splitlines())
                  if own in c[1:]}
    else:
        tip = _squash(folder, own, base, at)
        if not tip:
            return {}
        work, merges = {tip}, set()
    # every later commit but merges (a revert is never one): sha, commit time, message
    later = [x.strip().split("\0") for x in (_git(folder, "log", "--no-merges", "--format=%H%x00%ct%x00%B%x01", f"{tip}..{base}") or "").split("\x01")
             if "\0" in x]
    reverts = {c: re.findall(r"This reverts commit ([0-9a-f]{7,40})", body) for c, _, body in later}
    full = lambda s: (_git(folder, "rev-parse", "--verify", "--quiet", s + "^{commit}") or "").strip()
    reverted = any(full(s) in work | merges for ss in reverts.values() for s in ss)
    if not isinstance(at, (int, float)):
        return {"reverted": reverted}
    end = at + FOLLOW_UP_DAYS * 86400_000
    fix = any(not reverts[c] and _changes_lines_of(folder, c, work) for c, ct, _ in later if at < int(ct) * 1000 <= end)
    return {"reverted": reverted, "follow_up_fix": True if fix else False if now_ms >= end else None}


def _squash(folder, own, base, at):
    """The base's commit that squashed the branch at `own` (as GitHub's squash merge does): the one whose patch is the
    branch's own change since it last met the base. None when there's none."""
    mb = (_git(folder, "merge-base", own, base) or "").strip()
    want = (_git(folder, "patch-id", "--stable", stdin=_git(folder, "diff", mb, own) or "") or "").split() if mb else []
    if not want:
        return None
    since = [f"--since={int(at / 1000) - 7 * 86400}"] if isinstance(at, (int, float)) else ["-500"]
    pids = _git(folder, "patch-id", "--stable", stdin=_git(folder, "log", "-p", "--no-merges", "--format=commit %H", *since, f"{mb}..{base}") or "") or ""
    return next((c for p, c in (x.split() for x in pids.splitlines() if len(x.split()) == 2) if p == want[0]), None)


def _changes_lines_of(folder, c, work):
    """Commit `c` changes a line one of `work`'s commits last wrote."""
    return bool(_blamed(folder, c) & work)


@functools.lru_cache(maxsize=4096)
def _blamed(folder, c):
    """The commits that last wrote the lines `c` changes, blamed at its parent (which follows a rename): one blame per
    file, kept by commit, as every task whose 14 days take in `c` asks again."""
    ranges, path = {}, None
    for line in (_git(folder, "diff", "-U0", "-M", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/", f"{c}^", c) or "").splitlines():
        if line.startswith("--- "):
            path = line[6:] if line.startswith("--- a/") else None
        m = re.match(r"@@ -(\d+)(?:,(\d+))? ", line)
        if m and path and m.group(2) != "0":
            ranges.setdefault(path, []).append(f"-L{m.group(1)},+{m.group(2) or 1}")
    return frozenset(x[:40] for p, ls in ranges.items()
                     for x in (_git(folder, "blame", "--porcelain", *ls, f"{c}^", "--", p) or "").splitlines() if re.match(r"^[0-9a-f]{40} ", x))


def thumbs(paths):
    """(👍, 👎) the person left on the agents' messages, read from the person's messages in their session logs (a
    removed reaction takes one back). A message Claude Code logs twice (taken in mid-turn, then handed back by a
    stopped turn) and its replayed lines count once."""
    net = {"👍": 0, "👎": 0}
    for p in dict.fromkeys(os.path.realpath(x) for x in paths if isinstance(x, str)):
        try:
            f = open(p, errors="replace")
        except OSError:
            continue
        seen, last = set(), None
        with f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if _agent_said(o):
                    last = None  # the agent answered: the same words again are a message of their own
                    continue
                if 'from=\\"person' not in line:  # JSON escapes the tag's quotes
                    continue
                text, key = _person_text(o)
                if not text or key in seen or text == last:
                    continue
                seen.add(key)
                last = text
                for kind, emoji in REACTION.findall(text):
                    for e in net:
                        if emoji.startswith(e):
                            net[e] += 1 if kind == "reaction" else -1
    return max(net["👍"], 0), max(net["👎"], 0)


def _agent_said(o):
    """A line of the agent's own words, in Claude Code's, Codex's or pi's shape."""
    m, p = (o.get("message"), o.get("payload")) if isinstance(o, dict) else (None, None)
    return isinstance(o, dict) and (o.get("type") == "assistant" or isinstance(m, dict) and m.get("role") == "assistant"
                                    or isinstance(p, dict) and p.get("type") == "agent_message")


def _text(c):
    if isinstance(c, str):
        return c
    return "\n".join(x["text"] for x in c if isinstance(x, dict) and x.get("type") == "text" and isinstance(x.get("text"), str)) \
        if isinstance(c, list) else ""


def _person_text(o):
    """A message the person sent and a key it is logged under, in Claude Code's (typed, or taken in mid-turn), Codex's
    or pi's shape; ("", None) for anything else (the agent's words, a hook's, a compaction summary)."""
    if not isinstance(o, dict):
        return "", None
    p, m, a = o.get("payload"), o.get("message"), o.get("attachment")
    if isinstance(p, dict) and p.get("type") == "user_message":  # Codex (its response_item copy is skipped)
        return _text(p.get("message")), id(o)
    human = lambda x: not (isinstance(x.get("origin"), dict) and x["origin"].get("kind") not in (None, "human"))
    if o.get("type") == "attachment" and isinstance(a, dict) and a.get("type") == "queued_command":
        return (_text(a.get("prompt")), o.get("uuid") or id(o)) if a.get("commandMode") == "prompt" and human(a) else ("", None)
    if not isinstance(m, dict) or m.get("role") != "user" or o.get("isCompactSummary") or o.get("isMeta") or not human(o):
        return "", None
    if o.get("type") == "user":
        return _text(m.get("content")), o.get("uuid") or id(o)
    return (_text(m.get("content")), id(o)) if o.get("type") == "message" else ("", None)  # pi


# ---- scorecards: the ledger's done tasks grouped, each group's outcomes (docs/ouroboros.md, Measuring) -------------

def _now_ms():
    return int(time.time() * 1000)


def ledger(lists, evs, since_ms=0, now_ms=None):
    """One row per task done since `since_ms` and not reopened after (its last task.done): who did it, its tokens and
    its outcomes from all of `evs`, ids and numbers only. `lists` are task lists: a task still in one is read in its
    repo and session logs too."""
    from .store import is_task_list
    found = {}
    for d in lists:
        for t in d["tasks"] if is_task_list(d) else []:
            if isinstance(t, dict) and t.get("id") is not None:
                ref = f"{d['prefix']}-{t['id']}" if d.get("prefix") else str(t["id"])  # as saved() records it
                found[ref] = (d["folder"], dict(t, ref=ref))
    last = {}
    for e in evs:
        if isinstance(e, dict) and e.get("e") in ("task.done", "task.reopened") and isinstance(e.get("task"), str):
            last[e["task"]] = e
    rows = []
    for ref, e in last.items():
        if e["e"] != "task.done" or e.get("t", 0) < since_ms:
            continue
        folder, t = found.get(ref, (None, {"ref": ref}))
        rows.append(_row({"task": ref, "kind": t.get("kind") or e.get("archetype"), "archetype": e.get("archetype"),
                          "version": e.get("archetype_version"), "harness": e.get("agent"), "model": e.get("model"),
                          "effort": e.get("effort"), "routed": e.get("routed"), "tokens_in": e.get("tokens_in"), "tokens_out": e.get("tokens_out"),
                          **outcomes(t, evs, folder, now_ms)}))
    return rows


COUNTS = ("sent_back", "review_rounds", "reopened", "thumbs_up", "thumbs_down")


def _row(r):
    """A ledger row as the record's own rules allow (also another machine's): short id-like words, whole counts,
    true/false/None for what may be unknown. None when it isn't one."""
    if not isinstance(r, dict):
        return None
    out = {k: v if isinstance(v, str) and WORD.match(v) else None for k, v in r.items()
           if k in ("task", "kind", "archetype", "version", "harness", "model", "effort", "machine", "routed")}
    out.update({k: _n(r.get(k)) for k in COUNTS + ("tokens_in", "tokens_out")})
    out.update({k: r.get(k) if isinstance(r.get(k), bool) else None for k in ("follow_up_fix", "reverted")})
    for k in ("tokens_in", "tokens_out"):
        out[k] = out[k] if isinstance(r.get(k), int) else None
    return out


def card(rows):
    """A group's figures: counts of tasks, except review_rounds (a task's average) and tokens_per_accepted (the average
    over the tasks whose logs gave tokens). A not-yet-known outcome counts in neither part of its [yes, known]."""
    n = len(rows)
    known = lambda k: [r[k] for r in rows if isinstance(r.get(k), bool)]
    tokens = [r["tokens_in"] + (r["tokens_out"] or 0) for r in rows if r["tokens_in"] is not None]
    return {"tasks": n, "first_time": sum(not r["sent_back"] for r in rows), "sent_back": sum(r["sent_back"] > 0 for r in rows),
            "review_rounds": round(sum(r["review_rounds"] for r in rows) / n, 1) if n else 0,
            "reopened": sum(r["reopened"] > 0 for r in rows),
            "follow_up_fix": [sum(known("follow_up_fix")), len(known("follow_up_fix"))],
            "reverted": [sum(known("reverted")), len(known("reverted"))],
            "thumbs_up": sum(r["thumbs_up"] for r in rows), "thumbs_down": sum(r["thumbs_down"] for r in rows),
            "tokens_per_accepted": round(sum(tokens) / len(tokens)) if tokens else None}


ROUTE = ("kind", "harness", "model", "effort")


def scores(rows):
    """Scorecards per archetype@hash, and per task kind × harness × model × effort, most tasks first."""
    def by(key):
        groups = {}
        for r in rows:
            groups.setdefault(key(r), []).append(r)
        return sorted(groups.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))
    arch = lambda r: f"{r.get('archetype') or '?'}@{r['version']}" if r.get("version") else r.get("archetype") or "?"
    return {"tasks": len(rows),
            "by_archetype": [{"archetype": k, **card(v)} for k, v in by(arch)],
            "by_route": [{**dict(zip(ROUTE, k)), **card(v)} for k, v in by(lambda r: tuple(r.get(x) for x in ROUTE))]}


def _card_words(c):
    yes = lambda k: f"{c[k][0]} of {c[k][1]}"
    return (f"{c['tasks']} tasks, {c['first_time']} first time, {c['review_rounds']} review rounds, {c['reopened']} reopened, "
            f"follow-up fix {yes('follow_up_fix')}, reverted {yes('reverted')}, 👍 {c['thumbs_up']} 👎 {c['thumbs_down']}"
            + (f", {c['tokens_per_accepted']} tokens a task" if c["tokens_per_accepted"] is not None else ""))


def cmd_scores(args):
    days = max(1, min(int(args.days or KEEP_DAYS), 3660))
    now = _now_ms()
    from .store import read_list, store_files
    # --days picks the tasks; their history is all the record keeps
    rows = ledger(map(read_list, store_files()), events(KEEP_DAYS, now), now - days * 86400_000, now)
    unreached = []
    for m in [] if args.here else _others():
        r = _theirs(m, ["--days", str(days)], cmd="scores", timeout=300)  # git reads every task's repo
        if r is None:
            unreached.append(m)
        else:
            rows += [x for x in (_row(dict(x, machine=m)) if isinstance(x, dict) else None for x in r.get("rows") or []) if x]
    out = {"days": days, **scores(rows), "rows": rows, "unreached": unreached}
    if args.json:
        print(json.dumps(out, separators=(",", ":")))
        return 0
    lines = [f"{out['tasks']} tasks done in the last {days} days."]
    lines += [f"{c['archetype']}: {_card_words(c)}" for c in out["by_archetype"]]
    lines += [f"{' '.join(str(c[k] or '?') for k in ROUTE[1:])} ({c['kind'] or '?'}): {_card_words(c)}" for c in out["by_route"]]
    print("\n".join(lines) + (f"\n(Not reached: {', '.join(unreached)}.)" if unreached else ""))
    return 0
