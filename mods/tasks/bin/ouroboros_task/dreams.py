"""Dreams (docs/ouroboros.md, "Dreamers"): a dream's policy changes go through check(), apply together on their own
when every one passes (held for the person under `dreamers.apply: propose`), and land in the journal, from which
undo() reverses them. A change is {path, text}, text None to delete. Policy is a file in the person's archetypes or
rules folder; everything else is out of reach, and mechanism (MECHANISM) is named as such in the counterexample.
due() is the cadence the scheduler checks (scheduler.dream_pass), and start() starts a dream. garden() is the Gardener's
dream: survey() finds the rules that never fire and the seeds over BUDGETS, its scripts (script_dir()) measure and
rewrite what agents and the person see, and memory drops (graph `compress`, a change
{memory, scope}) are checked and journaled as proposals, never applied. reassess() is the Reassessor's: a low-scoring
or idle archetype's rewrite runs as a variant beside it (variant(), a share of picks) until the scores separate, and a
role file's is a proposal ({role, text}). route() is the Router's: the scorecards' ranking as routing.json's weights.
chart() is the Cartographer's (a move {space, stream} in the sidebar), shed() the Ouroboros's (retire what no task
started as), arrange() the Architect's (channels.json: news a stream's Guides aren't told). policy() reads the
execution policies (policies.json) the hooks follow, which the Reassessor tunes. ROWS holds each dreamer to
its row of "Dreamers": what it applies, and what it only proposes ({propose: <kind>, why}).
"""

import json
import os
import ast
import re
import secrets
import subprocess
import sys

from . import archetypes, base, rules, templates
from .base import Fail

# docs/ouroboros.md "Budgets", in characters (tokens x 4): mechanism, which no dream changes
BUDGETS = {"rule": 600, "archetype": 800}
CONTRACT = re.compile(r"Status: done\|partial\|blocked\|needs-input")


def root():
    if os.environ.get("OUROBOROS_DREAMS"):
        return os.environ["OUROBOROS_DREAMS"]
    if os.environ.get("OUROBOROS_TASK_STORE"):
        return os.path.join(os.path.dirname(base.STORE.rstrip("/")), "dreams")
    return os.path.join(base.WHERE.roots["data"], "dreams")


def journal_path():
    return os.path.join(root(), "journal.jsonl")


def log_dir():
    return os.path.join(base.WHERE.roots["data"], "context-log")


def ledger():
    from . import analytics
    return analytics.folder()


def mechanism():
    """What measures and enforces, by what it is: a dreamer that could edit these could make itself look good."""
    from . import settings
    return [(os.path.dirname(os.path.abspath(__file__)), "Ouroboros's code: hooks, sync, the ledger and this checker"),
            (root(), "the dream journal"), (ledger(), "the ledger"),
            (log_dir(), "the context log"),
            (base.STORE, "the task list"), (settings.SETTINGS, "the settings file")]


def _real(p):
    return os.path.realpath(os.path.abspath(p))


def _under(p, d):
    d = _real(d)
    return p == d or p.startswith(d.rstrip("/") + "/")


def _kind(p):
    """'archetype', 'rule', 'variant', 'routing', 'channels' or 'policies' for a policy file (by its real path), else
    None."""
    from . import routing
    if p == _real(routing.path()):
        return "routing"
    if p == _real(channels_path()):
        return "channels"
    if p == _real(policies_path()):
        return "policies"
    if os.path.dirname(p) == _real(script_dir()) and SCRIPT.fullmatch(os.path.basename(p)):
        return "script"
    for kind, d in (("archetype", archetypes.own_dir()), ("rule", rules.root()), ("variant", variant_dir())):
        if os.path.dirname(p) == _real(d) and p.endswith(".md") and \
                (kind == "rule" or archetypes.NAME.fullmatch(os.path.basename(p)[:-3])):
            return kind
    return None


def _composed(name, found):
    """(settings, bodies by level, level names) as an agent would start from it with `found` as the files."""
    levels = archetypes.chain(name, found)
    bodies = [lv["body"] if lv["body"] is not None else templates.instructions(archetypes.BASES[lv["name"]][0])
              for lv in levels]
    return archetypes.settings(levels), bodies, [lv["name"] for lv in levels]


def _contract(kind, bodies):
    # A task's terminal is a worker or helper, which ouro.py pins the contract for; a guide archetype can't be a task's
    from .ouro import WORKERS
    return kind in WORKERS or any(CONTRACT.search(b or "") for b in bodies)


def _archetypes(changes):
    """Counterexamples for the archetype changes taken together: every archetype that composed still composes, keeps
    the report contract, and a changed one keeps every line its unchanged parents give it."""
    old = archetypes.files()
    new, changed = dict(old), set()
    for p, text in changes:
        name = os.path.basename(p)[:-3]
        changed.add(name)
        if text is not None:
            new[name] = (text, "yours", p)
        elif name in archetypes.SHIPPED:
            new[name] = (archetypes.SHIPPED[name], "shipped", None)
        else:
            new.pop(name, None)
    out = []
    for name in sorted(set(old) | changed):
        try:
            conf, bodies, chain = _composed(name, old)
        except Fail:
            if name not in changed:
                continue   # already broken and untouched: not this dream's doing
            conf, bodies, chain = {"kind": "guide"}, [], [name]   # new, or mended: nothing to keep
        if name not in new:
            continue   # retired outright; a child it leaves broken is caught here
        try:
            conf2, bodies2, chain2 = _composed(name, new)
        except Fail as e:
            out.append(("composes", f"{name} doesn't compose: {e}"))
            continue
        kind, kind2 = conf["kind"], conf2["kind"]
        if conf2.get("mcp", "guides") not in (conf.get("mcp", "guides"), "none", []):
            out.append(("capability", f"{name}'s mcp would be {conf2.get('mcp')!r} (was {conf.get('mcp', 'guides')!r}): "
                                      "a dream never widens what tools an agent gets"))
        if _contract(kind, bodies) and not _contract(kind2, bodies2):
            out.append(("report-contract", f"{name}: a {kind2} started as it gets no report contract (it was a {kind} "
                                           "whose start pins it, and its words don't carry the Status line)"))
        if name in changed:
            have = {x.strip() for b in bodies2 for x in (b or "").splitlines()}
            for parent, body in zip(chain[:-1], bodies[:-1]):
                lost = [x.strip() for x in (body or "").splitlines() if x.strip() and x.strip() not in have]
                if parent not in changed and lost:
                    out.append(("parents", f"{name} loses {parent}'s line: {lost[0]}"))
    return out


def _memory(c, g):
    """A memory drop's counterexample, or None: only an unpinned memory entry, never the journal or the loop."""
    from . import graph
    i = c.get("memory")
    n = (graph.ask(g, {"op": "node", "id": i}) or {}).get("node") if isinstance(i, str) else None
    if not n or n.get("kind") != "memory" or n.get("scope") != c.get("scope"):
        return "memory", f"{i!r} is no memory entry in {c.get('scope')!r}"
    if n.get("pinned"):
        return "pinned", f"{i} is pinned memory: pruning never touches it"
    return None


# docs/ouroboros.md "Dreamers": what each dreamer may apply, and what it only proposes ("propose <kind>")
ROWS = {
    "dreamer-cartographer": {"membership", "propose nest", "propose merge", "propose split", "propose stream"},
    "dreamer-reassessor": {"variant", "retire variant", "archetype", "role", "policies", "retire policies", "propose policy"},
    "dreamer-router": {"routing", "retire routing"},
    "dreamer-gardener": {"rule", "retire rule", "archetype", "memory", "script", "retire script", "propose task"},
    "dreamer-ouroboros": {"retire archetype", "retire rule", "retire variant", "propose task", "propose setting",
                          "propose hook"},
    "dreamer-architect": {"channels", "retire channels", "propose guide"},
}


def _what(c):
    """A change's word in ROWS, or None for a path that is no policy (refused on its own)."""
    for k in ("memory", "role"):
        if k in c:
            return k
    if "propose" in c:
        return f"propose {c['propose']}"
    if "space" in c:
        return "membership"
    kind = _kind(_real(c["path"])) if isinstance(c.get("path"), str) and os.path.isabs(c["path"]) else None
    return kind and (f"retire {kind}" if c.get("text") is None else kind)


def _manner(dreamer, c, changes):
    """A row's own limit on how a kind changes, or None: the Gardener only shortens, and the Reassessor writes an
    archetype only as the variant it settles this dream."""
    if c.get("text") is None or "path" not in c:
        return None
    p, kind = _real(c["path"]), _what(c)
    if dreamer == "dreamer-gardener" and kind in ("rule", "archetype") and len(c["text"]) >= len(_read(p) or ""):
        return f"{p}: the Gardener only shortens what is there"
    if dreamer == "dreamer-reassessor" and kind == "archetype":
        v = _real(os.path.join(variant_dir(), os.path.basename(p)))
        if _read(v) != c["text"] or not any(_real(x.get("path") or "/") == v and x.get("text") is None for x in changes):
            return f"{p}: the Reassessor writes an archetype only as its variant that settles this dream"
    return None


def check(changes, g=None, dreamer=None):
    """[{check, path, counterexample}] for a dream's changes; [] when all pass. `g`: a graph client for memory drops;
    `dreamer`: held to its row of ROWS (one not there is refused)."""
    from .ouro import CAP
    out, arch, var, seen = [], [], [], set()
    if g is None and any("memory" in c for c in changes):
        from . import graph
        g = graph.client()
        try:
            return check(changes, g, dreamer)
        finally:
            _close(g)
    if dreamer is not None and dreamer not in ROWS:
        return [{"check": "row", "path": "", "counterexample": f"{dreamer!r} is no dreamer: {', '.join(ROWS)}"}]
    for c in changes:
        what = _what(c)
        if dreamer and what and what not in ROWS[dreamer]:
            out.append({"check": "row", "path": c.get("path") or "", "counterexample": f"{dreamer} may not {what}: "
                        f"its row allows {', '.join(sorted(ROWS[dreamer]))}"})
            continue
        how = _manner(dreamer, c, changes)
        if how:
            out.append({"check": "row", "path": c["path"], "counterexample": how})
        if "propose" in c:
            if not isinstance(c["propose"], str) or not re.fullmatch(r"[a-z]+", c["propose"]) or \
                    not isinstance(c.get("why"), str) or not c["why"].strip():
                out.append({"check": "proposal", "path": "", "counterexample": f"{c!r} is no proposal: a kind and its why"})
            continue
        if "space" in c:
            bad = _membership(c) or (f"{c['space']} is moved twice in one dream" if ("space", c["space"]) in seen else None)
            seen.add(("space", c.get("space")))
            if bad:
                out.append({"check": "membership", "path": "", "counterexample": bad})
            continue
        if "memory" in c:
            bad = _memory(c, g)
            if bad:
                out.append({"check": bad[0], "path": "", "counterexample": bad[1]})
            continue
        if "role" in c:
            if c["role"] not in archetypes.BASES or not isinstance(c.get("text"), str) or not c["text"].strip():
                out.append({"check": "role", "path": "", "counterexample": f"{c['role']!r} is no role file's words"})
            continue
        p, text = _real(c["path"]), c.get("text")
        hit = next((what for d, what in mechanism() if _under(p, d)), None)
        kind = None if hit or not os.path.isabs(c["path"]) or os.path.isdir(p) else _kind(p)
        if p in seen:
            out.append({"check": "once", "path": p, "counterexample": f"{p} is changed twice in one dream, so undo "
                        "couldn't tell which text to expect"})
        seen.add(p)
        name = os.path.basename(p)[:-3]
        varies = archetypes.files().get(name) if kind == "variant" else None
        cap = BUDGETS.get("archetype" if kind == "variant" else kind)
        if cap and text is not None and len(text) > cap and \
                len(text) >= len(varies[0] if varies else _read(p) or ""):   # a variant: held to the words it varies
            out.append({"check": "budget", "path": p, "counterexample": f"{p} would be {len(text)} characters, over "
                        f"a {kind} file's budget of {cap}, and no shorter than it was"})
        if hit:
            out.append({"check": "mechanism", "path": p, "counterexample": f"{p} is {hit}: no dream changes it"})
        elif not kind:
            out.append({"check": "policy", "path": p, "counterexample": f"{p} is not policy: only an .md file, by its "
                        "absolute path, in the person's archetypes or rules folder"})
        elif kind == "archetype":
            arch.append((p, text))
        elif kind == "script" and text is not None:
            out += [{"check": k, "path": p, "counterexample": f"{p}: {why}"} for k, why in _script(text)]
        elif kind == "channels":
            try:
                text is None or parse_channels(text)
            except ValueError as e:
                out.append({"check": "told", "path": p, "counterexample": f"{p}: {e}"})
        elif kind == "policies":
            try:
                now = _policies()
                if now is None or _outputs(now) != ({} if text is None else _outputs(parse_policies(text))):
                    out.append({"check": "output", "path": p, "counterexample": f"{p}: output is the person's to set (its "
                                "cut replaces what their own PostToolUse hooks left): propose it, {propose: policy, why}"})
            except ValueError as e:
                out.append({"check": "policies", "path": p, "counterexample": f"{p}: {e}"})
        elif kind == "routing":
            from . import routing
            try:
                text is None or routing.parse(text)
            except ValueError as e:
                out.append({"check": "fallback", "path": p, "counterexample": f"{p}: {e}"})
        elif kind == "variant":
            if text is None:
                continue   # a variant retired: its archetype is left as it is
            if not varies or _guide(name):
                out.append({"check": "variant", "path": p, "counterexample": f"{p} varies {name}, which is no task's "
                            "archetype of the person's or shipped"})
            else:
                var.append((p, text))
        elif text is not None:
            r = rules.rule(text, "user", p, os.path.basename(p)[:-3])
            if not r:
                out.append({"check": "rule", "path": p, "counterexample": f"{p} has no words, so it never fires"})
            elif len(r["body"]) > CAP:
                out.append({"check": "cap", "path": p, "counterexample": f"{p}'s words are {len(r['body'])} characters, "
                            f"over a hook's {CAP}"})
    for group in (arch, var):   # apart: in one call a variant of a name would mask that archetype's own change
        out += [{"check": k, "path": "", "counterexample": why} for k, why in (_archetypes(group) if group else [])]
    return out


def _close(g):
    if hasattr(g, "close"):
        g.close()


def _read(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _write(p, text):
    if text is None:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.dream-{secrets.token_hex(3)}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)


def _record(entry):
    os.makedirs(root(), mode=0o700, exist_ok=True)
    fd = os.open(journal_path(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, (json.dumps(entry, separators=(",", ":")) + "\n").encode())
    finally:
        os.close(fd)
    return entry


def journal():
    """Every entry, oldest first: dreams (applied, proposed, refused, or applying when cut off) and undos. A dream's
    later state line updates its entry; a torn line is skipped."""
    out, by = [], {}
    try:
        with open(journal_path(), encoding="utf-8") as f:
            for x in f:
                try:
                    e = json.loads(x)
                except ValueError:
                    continue
                if e.get("id") in by and set(e) == {"id", "state"}:
                    by[e["id"]]["state"] = e["state"]
                elif isinstance(e, dict):
                    by[e.get("id")] = e
                    out.append(e)
    except FileNotFoundError:
        pass
    return out


def _mode():
    from .settings import read_settings
    d = (read_settings().get("everywhere") or {}).get("dreamers") or {}
    return "propose" if isinstance(d, dict) and d.get("apply") == "propose" else "apply"


def dream(dreamer, changes, saw="", evidence="", g=None):
    """Check, then apply all or none, and journal it. -> the entry; its counterexamples go back to the dreamer. A
    memory drop is only ever a proposal: it is checked and journaled, and the person applies it."""
    bad = check(changes, g, dreamer)
    held = lambda c: "memory" in c or "role" in c or "propose" in c
    files = [c for c in changes if not held(c)]
    state = "refused" if bad else "proposed" if changes and (_mode() == "propose" or not files) else "applied"
    done = [{"space": c["space"], "before": None if bad else _stream_of(c["space"]), "after": c.get("stream")}
            if "space" in c else
            {"path": _real(c["path"]), "before": None if bad else _read(_real(c["path"])), "after": c.get("text")}
            for c in files]
    t = base.now()
    entry = {"id": f"dream-{t}-{secrets.token_hex(2)}", "t": t, "dreamer": dreamer, "saw": saw, "evidence": evidence,
             "state": "applying" if state == "applied" else state, "changes": done,
             "proposals": [] if bad else [c for c in changes if held(c)], "counterexamples": bad}
    _record(entry)   # before any file moves, so a crash mid-way still leaves what undo needs
    if state == "applied":
        written = []
        try:
            for c in done:
                _put(c, c["after"])
                written.append(c)
        except (OSError, Fail):
            for c in reversed(written):
                _put(c, c["before"])
            _record({"id": entry["id"], "state": "failed"})
            raise
        _record({"id": entry["id"], "state": "applied"})
    return {**entry, "state": state}


def undo(dream_id):
    """Put back what an applied dream changed, refused if any of its files changed since. -> the undo's entry."""
    entries = journal()
    e = next((x for x in entries if x.get("id") == dream_id), None)
    if not e or e.get("state") not in ("applied", "applying"):
        raise Fail(f"No applied dream {dream_id} in the journal.")
    if any(x.get("undo") == dream_id for x in entries):
        raise Fail(f"{dream_id} is already undone.")
    # a file already at its before (a dream cut off mid-way) needs nothing
    now = lambda c: _stream_of(c["space"]) if "space" in c else _read(c["path"])
    moved = [c.get("path") or c.get("space") for c in e["changes"] if now(c) not in (c["after"], c["before"])]
    if moved:
        raise Fail(f"Changed since {dream_id}: {', '.join(moved)}. Nothing was undone.")
    for c in reversed(e["changes"]):
        if now(c) != c["before"]:
            _put(c, c["before"])
    t = base.now()
    return _record({"id": f"undo-{t}-{secrets.token_hex(2)}", "t": t, "undo": dream_id, "state": "undone",
                    "changes": [{**c, "before": c["after"], "after": c["before"]} for c in e["changes"]]})


# ---- the Gardener: rules that never fire, seeds over budget, memory compress proposals ---------------------------

WINDOW = 14 * 86400_000   # a rule older than this with no injection in it never fires


def _log(since):
    out = []
    try:
        names = sorted(f for f in os.listdir(log_dir()) if f.endswith(".jsonl"))
    except OSError:
        return out
    for f in names:
        try:
            with open(os.path.join(log_dir(), f), encoding="utf-8") as fh:
                for x in fh:
                    try:
                        e = json.loads(x)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and isinstance(e.get("t"), int) and e["t"] >= since:
                        out.append(e)
        except OSError:
            continue
    return out


def survey(now, g):
    """{never_fired, over_budget: [{path, id, n}], memory: [compress proposals]}. No log rows in the window, no
    verdict on firing: an empty log is no evidence; nor for an id the log can't hold (rules.WORD)."""
    from . import graph
    rows = _log(now - WINDOW)
    fired = {e.get("rule") for e in rows if e.get("e") == "injected" and e.get("layer") == "user"}
    never, over = [], []
    for kind, d in (("rule", rules.root()), ("archetype", archetypes.own_dir())):
        try:
            names = sorted(f for f in os.listdir(d) if f.endswith(".md") and not f.startswith("."))
        except OSError:
            continue
        for f in names:
            p = _real(os.path.join(d, f))
            if _kind(p) != kind:
                continue
            text = _read(p) or ""
            r = rules.rule(text, "user", p, f[:-3]) if kind == "rule" else None
            if r and rows and rules.WORD.match(r["id"]) and r["id"] not in fired and os.path.getmtime(p) * 1000 <= now - WINDOW:
                never.append({"path": p, "id": r["id"], "n": len(text)})
            elif len(text) > BUDGETS[kind]:
                over.append({"path": p, "id": f[:-3], "n": len(text)})
    mem = {n["id"]: n["scope"] for n in (graph.ask(g, {"op": "nodes", "kind": "memory"}) or {}).get("nodes") or []}
    memory = [{"memory": x["drop"], "scope": sc, "why": x.get("why"), "of": x.get("of")} for sc in sorted(set(mem.values()))
              for x in (graph.ask(g, {"op": "compress", "scope": sc}) or {}).get("proposals") or [] if x.get("drop") in mem]
    return {"never_fired": never, "over_budget": over, "memory": memory, "rows": len(rows)}


def garden(now, shorter=None):
    """One Gardener dream: retire the person's rules that never fire, put in the shorter words the Gardener wrote for
    each seed over budget ({path: text}), and propose compress's memory drops that pass the checker. -> its entry."""
    from . import graph
    g = graph.client()
    try:
        return _garden(now, {_real(p): t for p, t in (shorter or {}).items()}, g)
    finally:
        _close(g)


def _garden(now, shorter, g):
    s = survey(now, g)
    ran, said = run_scripts(now)
    changes = [{"path": r["path"], "text": None} for r in s["never_fired"]]
    changes += [{"path": r["path"], "text": shorter[r["path"]]} for r in s["over_budget"] if r["path"] in shorter]
    for n, o in ran:   # each script's changes checked alone, so one refused script never holds back the rest
        taken = {_real(c["path"]) for c in changes if isinstance(c.get("path"), str)}
        bad = check(o["changes"], g, "dreamer-gardener") or \
            [{"counterexample": f"{c['path']} is changed elsewhere in this dream"} for c in o["changes"]
             if "path" in c and _real(c["path"]) in taken]
        if bad:
            said.append(f"{n}'s changes refused: {bad[0]['counterexample']}")
        else:
            changes += o["changes"]
    kept, held = [], []
    for m in s["memory"]:
        bad = check([m], g)
        (held if bad else kept).append((m, bad))
    days = WINDOW // DAY
    evidence = "; ".join([f"{r['id']}: no injection in {days} days ({s['rows']} log rows)" for r in s["never_fired"]] +
                         [f"{r['id']}: {r['n']} characters, budget {BUDGETS[_kind(r['path'])]}" for r in s["over_budget"]] +
                         [f"{n}: {json.dumps(o.get('measure'))[:400]}" for n, o in ran if "measure" in o])
    over = {r["path"] for r in s["over_budget"]}
    saw = "; ".join([f"{r['id']} over budget, no shorter words given" for r in s["over_budget"] if r["path"] not in shorter] +
                    [f"{p}: shorter words given but it is not over budget, left as is" for p in shorter if p not in over] +
                    [f"compress proposed dropping {m['memory']}, refused: {bad[0]['counterexample']}" for m, bad in held] +
                    said)
    return dream("dreamer-gardener", changes + [m for m, _ in kept], saw=saw, evidence=evidence, g=g)


# ---- the Gardener's scripts: measurements and rewriters it writes as policy, vetted before they land or run --------

SCRIPT = re.compile(r"[a-z0-9][a-z0-9_-]*\.py")
READS = {"json", "os", "re", "sys", "glob", "pathlib", "collections", "math", "statistics", "hashlib", "difflib",
         "itertools", "functools", "textwrap", "string", "fnmatch", "unicodedata", "heapq", "bisect", "datetime", "time"}
WRITES = {"system", "remove", "unlink", "rename", "renames", "replace", "rmdir", "removedirs", "makedirs", "mkdir",
          "write", "writelines", "write_text", "write_bytes", "popen", "truncate", "ftruncate", "chmod", "chown",
          "symlink", "link", "symlink_to", "hardlink_to", "chflags", "lchflags", "setxattr", "removexattr", "lchmod",
          "lchown", "f_globals", "f_locals", "f_back", "f_builtins", "gi_frame", "tb_frame", "cr_frame", "ag_frame", "touch", "kill", "killpg", "fork", "fdopen", "putenv",
          "unsetenv", "chdir", "utime", "mkfifo", "mknod", "startfile"}
RUNS = {"exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals", "vars", "locals",
        "breakpoint", "input"}
SCRIPT_TIMEOUT = 60   # seconds a script may run in a dream
# The vet's second half, at run time: an audit hook (argv[1]: mechanism folders) refuses before the script's first line
# any write, delete, process, socket or native code, and any read under mechanism. A vet, not an OS sandbox.
GUARD = r"""
import json, os, sys
(deny, allow), script = json.loads(sys.argv[1]), sys.argv[2]
allow += [os.path.realpath(x) for x in (sys.prefix, sys.base_prefix, os.path.dirname(os.__file__))]
W = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
# Everything the hook uses is bound now, so nothing the script rebinds later reaches it.
def hook(ev, args, _any=any, _int=int, _is=isinstance, _rp=os.path.realpath, _type=type, _str=str, _bytes=bytes, _deny=tuple(deny), _allow=tuple(allow),
         _W=W, _No=PermissionError, _NoMod=ImportError, _pre=frozenset(("subprocess", "socket", "ctypes", "shutil", "winreg", "gc")),
         _mods=frozenset(("_posixsubprocess", "subprocess", "_socket", "socket", "_ctypes", "ctypes", "_winapi", "msvcrt",
                          "multiprocessing", "_multiprocessing", "pty", "fcntl", "mmap", "shutil", "importlib")),
         _evs=frozenset({
            "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.symlink", "os.link",
            "os.truncate", "os.utime", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty",
            "os.kill", "os.killpg", "os.putenv", "os.unsetenv", "os.chdir", "os.startfile", "os.chflags", "os.setxattr",
            "os.removexattr", "os.lchflags", "sys.addaudithook", "sys._getframe", "sys._current_frames", "object.__getattr__"})):
    if ev in ("open", "os.listdir", "os.scandir", "glob.glob", "os.stat"):
        p = args[0] if args else "."
        if ev == "open" and (_is(p, _int) or _any(c in (args[1] or "") for c in "wax+") or (args[2] or 0) & _W):
            raise _No("a Gardener script writes nothing")
        if _type(p) not in (_str, _bytes):   # a path object could answer one path here and another to open
            raise _No("a Gardener script opens by a plain string path")
        r = _rp(p.decode() if _is(p, _bytes) else p)
        inside = lambda ds: _any(r == d or r.startswith(d + "/") for d in ds)
        if inside(_deny) or not inside(_allow):
            raise _No(r + " is not handed to a Gardener script")
    elif ev == "import" and args[0].split(".")[0] in _mods:
        raise _NoMod("a Gardener script may not import " + args[0])
    elif ev.split(".")[0] in _pre or ev in _evs:
        raise _No("a Gardener script may not " + ev)
sys.argv = [script]
import runpy
sys.addaudithook(hook)
runpy.run_path(script, run_name="__main__")
"""


def script_dir():
    """gardener/, beside the person's archetypes folder: the Gardener's scripts."""
    return os.path.join(os.path.dirname(archetypes.own_dir().rstrip("/")), "gardener")


def _script(text):
    """[(check, why)] for a script's words: it names no mechanism path, writes and runs nothing (its rewrites are
    printed as changes, which the dream checks), and imports only READS. GUARD enforces the same at run time, and
    holds its reads to the folders it is handed."""
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [("script", f"it doesn't parse: {e.msg}, line {e.lineno}")]
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            v = n.value.strip()
            p = _real(os.path.expanduser(v)) if v.startswith(("/", "~")) and "\n" not in v else None
            hit = "Ouroboros's code" if "ouroboros_task" in v else \
                next((what for d, what in mechanism() if p and _under(p, d)), None)
            if hit:
                out.append(("mechanism", f"it names {v!r}, {hit}: a script reads only what it is handed"))
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            out += [("script", f"it imports {m}: only {', '.join(sorted(READS))}") for m in mods
                    if m.split(".")[0] not in READS or (isinstance(n, ast.ImportFrom) and n.level)]
            out += [("script", f"it imports {a.name}: a script writes and runs nothing") for a in n.names
                    if isinstance(n, ast.ImportFrom) and (a.name in WRITES | RUNS | {"open", "modules", "*"} or
                                                          a.name.startswith(("_", "exec", "spawn", "posix_spawn")))]
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.append(("script", f"it sets .{n.attr}: a script changes no module's or object's attributes"))
        elif isinstance(n, ast.Attribute) and (n.attr.startswith("_") or n.attr in WRITES | {"open", "modules", "Formatter", "get_field"} or
                                               n.attr.startswith(("exec", "spawn", "posix_spawn"))):
            out.append(("script", f"it uses .{n.attr}: a script writes and runs nothing, it prints its changes"))
        elif isinstance(n, ast.Name) and n.id in RUNS | {"__builtins__"}:
            out.append(("script", f"it uses {n.id}: a script runs no code but its own"))
        elif isinstance(n, ast.Call) and (getattr(n.func, "id", None) == "open" or getattr(n.func, "attr", None) == "open"):
            mode = (n.args[1:2] or [k.value for k in n.keywords if k.arg == "mode"] or [ast.Constant("r")])[0]
            if not (isinstance(mode, ast.Constant) and isinstance(mode.value, str) and set(mode.value) <= set("rbt")):
                out.append(("script", "it opens a file other than to read it"))
    return out


def run_scripts(now):
    """Run each script in script_dir() that passes _script(), its inputs as JSON on stdin; it prints one JSON object,
    {measure, changes}. -> ([(name, output)], [what went wrong, for the journal])."""
    try:
        names = sorted(f for f in os.listdir(script_dir()) if SCRIPT.fullmatch(f))
    except OSError:
        return [], []
    given = json.dumps({"now": now, "rules": rules.root(), "archetypes": archetypes.own_dir(), "context_log": _log(now - WINDOW),
                        "budgets": BUDGETS})
    ran, said = [], []
    for f in names:
        p = os.path.join(script_dir(), f)
        try:
            bad = _script(_read(p) or "")
        except (OSError, ValueError) as e:
            bad = [("script", f"it can't be read: {type(e).__name__}")]
        if bad:
            said.append(f"{f} not run: {bad[0][1]}")
            continue
        try:
            dirs = json.dumps([[_real(d) for d, _ in mechanism()],
                               [_real(d) for d in (rules.root(), archetypes.own_dir(), script_dir())]])
            r = subprocess.run([sys.executable, "-I", "-B", "-c", GUARD, dirs, p], input=given, capture_output=True, text=True,
                               timeout=SCRIPT_TIMEOUT, cwd=script_dir(), env={k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ})
        except (OSError, subprocess.TimeoutExpired) as e:
            said.append(f"{f} failed: {type(e).__name__}")
            continue
        try:
            o = json.loads(r.stdout) if r.returncode == 0 else None
        except ValueError:
            o = None
        if not isinstance(o, dict):
            said.append(f"{f} failed: exit {r.returncode}, " + (r.stderr.strip().splitlines() or ["no JSON object"])[-1][:200])
            continue
        cs = o.get("changes") or []
        ok = isinstance(cs, list) and all(isinstance(c, dict) and (
            set(c) <= {"path", "text"} and isinstance(c.get("path"), str) and isinstance(c.get("text", ""), (str, type(None)))
            or isinstance(c.get("propose"), str) and "path" not in c) for c in cs)
        if not ok:
            said.append(f"{f}'s changes ignored: only {{path, text}} or {{propose, why}} in a list")
        ran.append((f, {**o, "changes": cs if ok else []}))
    return ran, said


# ---- the Reassessor and the Router -----------------------------------------------------------------------------

VARIANT_SHARE = 0.25   # of a varied archetype's picks start on its variant


def _guide(name):
    try:
        return archetypes.settings(archetypes.chain(name))["kind"] == "guide"
    except Fail:
        return True


def variant_dir():
    return os.path.join(archetypes.own_dir(), "variants")


def variant(name, ref, share=VARIANT_SHARE):
    """The variant of archetype `name` task `ref` starts on (as archetypes.compose gives it), or None: a share of picks
    draw it, the same task always the same. A variant that can't compose gives way to the archetype."""
    from . import routing
    try:
        p = os.path.join(variant_dir(), f"{name}.md")
        text = _read(p) if archetypes.NAME.fullmatch(name or "") else None
        found = archetypes.files() if text is not None and routing.draw(f"{name}:{ref}") < share else {}
        if name not in found:
            return None
        found[name] = (text, "yours", p)
        a = archetypes.compose(name, found)
    except Exception:   # unreadable, or no longer composes: never stops a start
        return None
    return None if a["kind"] == "guide" else dict(a, variant=True)


def reassessable(now, rows, evs):
    """{low, idle, variants}: task archetypes scoring below their parent (each at least routing.MIN_TASKS done tasks
    on its current version), the person's own no task started as in WINDOW (no starts at all: no verdict), and running
    variants whose scores have separated from the current version's: one's lower bound above the other's upper
    (verdict better or worse). Each with its why."""
    from . import routing
    by = {}
    for r in rows:
        by.setdefault((r.get("archetype"), r.get("version")), []).append(r)
    found, cur = _task_archetypes()
    scored = {}
    for name, a in cur.items():
        rs = by.get((name, a["version"]), [])
        scored[name] = (routing.score(rs), len(rs)) if len(rs) >= routing.MIN_TASKS else None
    words = lambda name, v, sc: f"{name}@{v}: {sc[0]:.2f} over {sc[1]} tasks"
    low = [{"name": n, "why": f"{words(n, a['version'], scored[n])}, below {words(a['chain'][-2], cur[a['chain'][-2]]['version'], scored[a['chain'][-2]])}"}
           for n, a in cur.items() if len(a["chain"]) > 1 and scored[n] and scored.get(a["chain"][-2])
           and scored[n][0] < scored[a["chain"][-2]][0]]
    idle = _idle(now, evs, cur, found)
    variants = []
    names = sorted(_names(variant_dir()))
    for n in names:
        v = variant(n, "", share=1)
        if not v or n not in cur:
            variants.append({"name": n, "verdict": "worse", "why": f"{n}'s variant no longer composes as a task's archetype"})
            continue
        rs, cs = by.get((n, v["version"]), []), by.get((n, cur[n]["version"]), [])
        if len(rs) < routing.MIN_TASKS or len(cs) < routing.MIN_TASKS or v["version"] == cur[n]["version"]:
            continue
        (lo, hi), (clo, chi) = routing.bounds(rs), routing.bounds(cs)
        if lo > chi or hi < clo:
            variants.append({"name": n, "verdict": "better" if lo > chi else "worse",
                             "why": f"variant {n}@{v['version']}: {lo:.2f}-{hi:.2f} over {len(rs)} tasks, current "
                                    f"{cur[n]['version']}: {clo:.2f}-{chi:.2f} over {len(cs)}"})
    return {"low": low, "idle": idle, "variants": variants}


def _idle(now, evs, cur, found):
    """The person's own task archetypes no task started as in WINDOW, each with its why (no starts at all: none)."""
    starts = [e for e in evs if e.get("e") == "task.started" and e.get("t", 0) >= now - WINDOW]
    picked = {e.get("archetype") for e in starts}
    return [{"name": n, "why": f"{n}: no task started as it in {WINDOW // DAY} days ({len(starts)} starts)"}
            for n, a in cur.items() if starts and a["origin"] == "yours" and n not in picked
            and os.path.getmtime(found[n][2]) * 1000 <= now - WINDOW]


def _task_archetypes():
    """({name: file}, {name: composed}) of every archetype a task starts as."""
    found, cur = archetypes.files(), {}
    for name in sorted(set(found) | {"worker", "reviewer"}):
        try:
            a = archetypes.compose(name)
        except Fail:
            continue
        if a["kind"] != "guide":
            cur[name] = a
    return found, cur


def reassess(now, rewrites=None, rows=None, evs=None):
    """One Reassessor dream: a variant whose scores separated replaces its archetype or retires; the Reassessor's
    rewrite ({name: text}) of a low-scoring or idle archetype runs as a variant beside it, and of a role file
    (worker, reviewer, guide) is proposed. Winners are left alone. -> its entry."""
    from . import routing
    rows = routing.rows() if rows is None else rows
    evs = _events(now - WINDOW, now) if evs is None else evs
    s = reassessable(now, rows, evs)
    changes, saw = [], []
    for v in s["variants"]:
        p = _real(os.path.join(variant_dir(), f"{v['name']}.md"))
        if v["verdict"] == "better":
            changes.append({"path": os.path.join(archetypes.own_dir(), f"{v['name']}.md"), "text": _read(p)})
        changes.append({"path": p, "text": None})
    settled = {v["name"] for v in s["variants"]}
    running = set(_names(variant_dir())) - settled
    listed = {x["name"] for x in s["low"] + s["idle"]}
    for name, text in (rewrites or {}).items():
        if name in archetypes.BASES:
            changes.append({"role": name, "text": text})
        elif name in running or name in settled:
            saw.append(f"{name}: a variant {'already runs' if name in running else 'settles this dream'}, rewrite left")
        elif name not in listed:
            saw.append(f"{name}: neither low-scoring nor idle, left alone")
        else:
            changes.append({"path": os.path.join(variant_dir(), f"{name}.md"), "text": text})
    saw += [f"{x['name']}: no rewrite given" for x in s["low"] + s["idle"] if x["name"] not in (rewrites or {})]
    evidence = "; ".join(x["why"] for x in s["low"] + s["idle"] + s["variants"])
    return dream("dreamer-reassessor", changes, saw="; ".join(saw), evidence=evidence)


def _names(d):
    try:
        return [f[:-3] for f in os.listdir(d) if f.endswith(".md") and archetypes.NAME.fullmatch(f[:-3])]
    except OSError:
        return []


def route(rows=None):
    """One Router dream: each kind's routes as routing.ranked orders them from the scorecards, its score as the
    weight, written to routing.json when they moved. -> its entry."""
    from . import routing
    rows = routing.rows() if rows is None else rows
    kinds = {}
    for k in sorted({r["kind"] for r in rows if isinstance(r.get("kind"), str)}):
        rs = routing.ranked(rows, k)
        if rs and rs[0]["score"] > 0:
            kinds[k] = [{"harness": x["harness"], "model": x["model"], "effort": x["effort"],
                         "weight": round(x["score"], 3), "tasks": x["tasks"]} for x in rs]
    p = routing.path()
    text = json.dumps({"kinds": kinds}, indent=1) + "\n" if kinds else None
    evidence = "; ".join(f"{k}: " + ", ".join(f"{x['harness']} {x['model'] or '-'} {x['effort'] or '-'} {x['weight']} "
                                              f"({x['tasks']} tasks)" for x in rs) for k, rs in kinds.items())
    return dream("dreamer-router", [] if _read(p) == text else [{"path": p, "text": text}], evidence=evidence)


# ---- the Cartographer, the Ouroboros and the Architect -------------------------------------------------------------

STREAM = "dreamers"   # the Dreamers stream's id (core/spaces.js DREAMERS)


def _sidebar():
    """(the "ouroboros" document's value, its version) on this machine, which must serve the sidebar to change it."""
    from .carry_over import failed, rpc, why
    from .launch import _core_file, _dict
    from .machines import host_of
    core = _dict(_core_file("core.json")).get("id")
    host = host_of(_core_file("docs.json"), core)
    if host and host != core:
        raise Fail("The sidebar is served by another machine: spaces move only where it is served.")
    [d] = rpc(base.SESSION, [("doc.get", {"name": "ouroboros"})], timeout=10)
    if failed(d):
        raise Fail(f"The sidebar can't be read: {why(d)}")
    return (d.get("value") if isinstance(d.get("value"), dict) else {}), d.get("version") or 0


def _set_sidebar(value, version):
    from .carry_over import failed, rpc, why
    [d] = rpc(base.SESSION, [("doc.set", {"name": "ouroboros", "value": value, "version": version})], timeout=10)
    if failed(d):
        raise Fail(f"The sidebar didn't take the move: {why(d)}")


def _sections():
    try:
        v = _sidebar()[0].get("spaces-chat")
    except Fail:
        from .streams import streams
        return streams()
    return [s for s in (v or {}).get("sections") or [] if isinstance(s, dict) and s.get("id")]


def _stream_of(space):
    return next((s["id"] for s in _sections() if space in (s.get("spaces") or [])), None)


def _membership(c):
    """A move's counterexample, or None: a space into a stream of the sidebar's (None: back to its machine's top)."""
    space, to = c.get("space"), c.get("stream")
    if not isinstance(space, str) or not re.fullmatch(r"[\w.-]+(/[\w.-]+)?", space):
        return f"{space!r} is no space id"
    try:
        ids = [s["id"] for s in _sections()]
        at = _stream_of(space)
    except Fail as e:
        return str(e)
    if STREAM in (to, at):
        return f"{space}: the Dreamers stream holds only its Guides, so no space moves in or out of it"
    if to is not None and to not in ids:
        return f"{to!r} is no stream of the sidebar's: {', '.join(ids) or 'none'}"
    if to == at:
        return f"{space} is already {'in ' + to if to else 'in no stream'}"
    return None


def _move(space, to):
    v, version = _sidebar()
    bar = v.get("spaces-chat") if isinstance(v.get("spaces-chat"), dict) else {}
    sections = [dict(s, spaces=[x for x in s.get("spaces") or [] if x != space] + ([space] if s.get("id") == to else []))
                if isinstance(s, dict) else s for s in bar.get("sections") or []]
    _set_sidebar({**v, "spaces-chat": {**bar, "sections": sections}}, version)


def _put(c, value):
    if "space" in c:
        _move(c["space"], value)
    else:
        _write(c["path"], value)


def _whys(xs):
    return "; ".join(f"{x.get('space') or x.get('propose')} to {x['stream']}: {x.get('why')}" if "space" in x
                     else f"{x.get('propose')}: {x.get('why')}" for x in xs)


def chart(moves, proposals=None):
    """One Cartographer dream: its moves ({space, stream, why}) applied, nesting, merges, splits and new streams
    ({propose, why, ...}) proposed. -> its entry."""
    changes = [{"space": m.get("space"), "stream": m.get("stream")} for m in moves] + list(proposals or [])
    return dream("dreamer-cartographer", changes, evidence=_whys(list(moves) + list(proposals or [])))


def shed(now, proposals=None, evs=None):
    """One Ouroboros dream: the person's task archetypes no task started as in WINDOW retire, but one a variant still
    runs for or another archetype in use extends; code, hooks and settings are only proposed ({propose, why}).
    -> its entry."""
    evs = _events(now - WINDOW, now) if evs is None else evs
    found, cur = _task_archetypes()
    idle = _idle(now, evs, cur, found)
    out = {x["name"] for x in idle} - set(_names(variant_dir()))
    while True:   # an archetype that stays keeps every parent it extends
        chains = []
        for n in set(found) - out:
            try:
                chains.append([lv["name"] for lv in archetypes.chain(n)])
            except Fail:
                continue
        kept = {p for ch in chains for p in ch[:-1]} & out
        if not kept:
            break
        out -= kept
    gone = [x for x in idle if x["name"] in out]
    changes = [{"path": found[x["name"]][2], "text": None} for x in gone] + list(proposals or [])
    saw = "; ".join(f"{x['name']}: idle, but a variant runs for it or one in use extends it" for x in idle if x not in gone)
    return dream("dreamer-ouroboros", changes, saw=saw,
                 evidence="; ".join([x["why"] for x in gone] + ([_whys(proposals)] if proposals else [])))


NEWS = ("ready", "needs-you", "failed", "stalled", "working-again", "told", "over-budget", "accept-failed", "done", "start-blocked")
TOLD = ("needs-you", "failed", "ready", "start-blocked")   # what needs the person: never quieted
VOLUME = ("task.ready", "task.needs_you", "task.stopped")


def channels_path():
    """channels.json, beside the person's archetypes folder: the news each stream's Guides aren't told."""
    return os.path.join(os.path.dirname(archetypes.own_dir().rstrip("/")), "channels.json")


def parse_channels(text):
    """{stream id: [news events not told]}; ValueError, saying why, for anything else or a TOLD event quieted."""
    d = json.loads(text)
    quiet = d.get("quiet") if isinstance(d, dict) else None
    if not isinstance(quiet, dict):
        raise ValueError("it has no quiet map")
    for k, evs in quiet.items():
        if not isinstance(evs, list) or not all(e in NEWS for e in evs):
            raise ValueError(f"{k}'s quiet news isn't a list of {', '.join(NEWS)}")
        if set(evs) & set(TOLD):
            raise ValueError(f"{k} would not be told {', '.join(e for e in TOLD if e in evs)}: what needs the person "
                             "is always told")
    return quiet


def arrange(now, quiet, proposals=None, evs=None):
    """One Architect dream: who is told what as channels.json ({stream id: [news not told]}, empty: everything), new
    Guides only proposed ({propose: "guide", stream, why}). Its evidence: each stream's news volume in WINDOW.
    -> its entry."""
    from .settings import bare
    evs = _events(now - WINDOW, now) if evs is None else evs
    secs = _sections()
    of = {bare(sp): s["id"] for s in secs for sp in s.get("spaces") or []}
    n = {}
    for e in evs:
        if e.get("e") in VOLUME and e.get("t", 0) >= now - WINDOW and of.get(bare(e.get("space") or "")):
            n[of[bare(e["space"])]] = n.get(of[bare(e["space"])], 0) + 1
    unknown = [k for k in quiet or {} if k not in {s["id"] for s in secs}]
    p = channels_path()
    text = json.dumps({"quiet": dict(quiet)}, indent=1) + "\n" if quiet else None
    changes = ([] if _read(p) == text else [{"path": p, "text": text}]) + list(proposals or [])
    evidence = "; ".join([f"{s['id']}: {n.get(s['id'], 0)} news in {WINDOW // DAY} days" for s in secs] +
                         ([_whys(proposals)] if proposals else []))
    return dream("dreamer-architect", changes, saw="; ".join(f"{k}: no such stream now" for k in unknown),
                 evidence=evidence)


# ---- execution policies (docs/ouroboros.md "Execution policies a dream may tune") ------------------------------------

# The shipped policy. What PreCompact keeps of the task and the pinned report contract is mechanism, never a field.
POLICY = {"failures": 3,     # recent failures the compaction summary keeps
          "output": 0,       # characters of an oversized tool output that enter context, the rest saved; 0: never cut.
                             # The person's alone: check() refuses a dream that changes it
          "hold": False}     # hold a worker's first attempt to finish once
# output: 0, or the range; failures: what fits a hook's CAP beside the pinned contract
BOUNDS = {"failures": range(0, 7), "output": (0, 2000, 100000)}
SCOPES = ("archetypes", "kinds")   # then "all": an archetype's policy, then its task kind's, then everyone's


def policies_path():
    """policies.json, beside the person's archetypes folder."""
    return os.path.join(os.path.dirname(archetypes.own_dir().rstrip("/")), "policies.json")


def _fields(where, d):
    if not isinstance(d, dict):
        raise ValueError(f"{where} isn't a map of {', '.join(POLICY)}")
    for k, v in d.items():
        num = isinstance(v, int) and not isinstance(v, bool)
        ok = isinstance(v, bool) if k == "hold" else num and v in BOUNDS["failures"] if k == "failures" else \
            num and (v == 0 or BOUNDS["output"][1] <= v <= BOUNDS["output"][2]) if k == "output" else False
        if not ok:
            raise ValueError(f"{where}'s {k} = {v!r}: " + (
                "hold is true or false" if k == "hold" else
                f"failures is a whole number from 0 to {BOUNDS['failures'].stop - 1}" if k == "failures" else
                f"output is 0 (never cut) or from {BOUNDS['output'][1]} to {BOUNDS['output'][2]}" if k == "output" else
                f"no such policy, only {', '.join(POLICY)}"))
    return d


def parse_policies(text):
    """{"all": fields, "archetypes": {name: fields}, "kinds": {kind: fields}}; ValueError, saying why, for anything
    else."""
    d = json.loads(text)
    if not isinstance(d, dict) or set(d) - {"all", *SCOPES}:
        raise ValueError(f"it holds only all, {', '.join(SCOPES)}")
    _fields("all", d.get("all", {}))
    for s in SCOPES:
        if not isinstance(d.get(s, {}), dict):
            raise ValueError(f"{s} isn't a map")
        for k, v in d.get(s, {}).items():
            _fields(f"{s}.{k}", v)
    return d


def _policies():
    """policies.json as parse_policies reads it; {} when there is none, None when it doesn't parse (the person's to fix:
    no dream writes over it)."""
    try:
        with open(policies_path(), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return {}
    try:
        return parse_policies(text)
    except ValueError:
        return None


def _outputs(d):
    """Every output a policies map sets, by where: what no dream may change."""
    return {(s, k): v["output"] for s in SCOPES for k, v in d.get(s, {}).items() if "output" in v} | \
        ({("all", ""): d["all"]["output"]} if "output" in d.get("all", {}) else {})


def policy(w):
    """The execution policy for an agent (ouro.who's): its archetype's, then its task kind's, then all, over POLICY. A
    file that doesn't parse gives way to the shipped policy."""
    d = _policies() or {}
    return {**POLICY, **d.get("all", {}), **d.get("kinds", {}).get(w.get("task_kind") or w.get("archetype"), {}),
            **d.get("archetypes", {}).get(w.get("archetype"), {})}


# ---- cadence: the scheduler starts each dreamer past its threshold, at most once a day, at least once a week ---------

DAY, WEEK = 86400_000, 7 * 86400_000
THRESHOLD = 20_000_000   # tokens, weighted, since a dreamer's last dream
SIGNAL_SCALE = 10        # this many of a dreamer's own signals since its last dream double its weight, at most
SIGNALS = {   # what each prunes, as the record's events (analytics.EVENTS)
    "dreamer-cartographer": ("task.added",),
    "dreamer-reassessor": ("task.started",),
    "dreamer-router": ("task.done",),
    "dreamer-gardener": ("context.injected",),
    "dreamer-ouroboros": ("settings.changed", "ouroboros.updated"),
    "dreamer-architect": ("task.ready", "task.needs_you", "task.stopped"),
}
DREAMERS = tuple(SIGNALS)
ON = ("dreamer-gardener",)   # Settings › Agents › Dreamers unset


def read_settings():
    from .settings import read_settings
    return read_settings()


def on():
    """The dreamers Settings › Agents › Dreamers has on (everywhere.dreamers.on, their concerns: ["gardener"]); the
    others stay defined but never start."""
    v = ((read_settings().get("everywhere") or {}).get("dreamers") or {}).get("on")
    return tuple(d for d in DREAMERS if d.removeprefix("dreamer-") in v) if isinstance(v, list) else ON


def _cadence_path():
    return os.path.join(root(), "cadence.json")


def cadence_state():
    """{"since": when the clock started, <dreamer>: its last dream's start}, ms."""
    try:
        with open(_cadence_path()) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cadence(d):
    os.makedirs(root(), mode=0o700, exist_ok=True)
    tmp = f"{_cadence_path()}.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, _cadence_path())


def _events(since, now):
    from . import analytics
    days = min(analytics.KEEP_DAYS, (now - since) // DAY + 2)
    return [e for e in analytics.events(days, now_ms=now) if since <= e.get("t", 0) <= now]


def budget(dreamer, evs):
    """The fleet's tokens in `evs`, weighted by the dreamer's own signals among them: at most double, so a frequent
    signal (a context injection per prompt) can't make every day's tokens a dream."""
    tokens = sum(_n(e.get("tokens_in")) + _n(e.get("tokens_out")) for e in evs if e.get("e") == "task.done")
    signals = sum(e.get("e") in SIGNALS[dreamer] for e in evs)
    return tokens * (1 + min(signals, SIGNAL_SCALE) / SIGNAL_SCALE)


def _n(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


def due(now):
    """[(dreamer, why)] to start now. The first call starts the clock."""
    st = cadence_state()
    if not isinstance(st.get("since"), int):
        _save_cadence({**st, "since": now})
        return []
    out, evs, mine = [], None, on()
    for d in mine:
        dreamt = isinstance(st.get(d), int)
        last = st[d] if dreamt else st["since"]
        if dreamt and now - last < DAY:
            continue
        evs = evs if evs is not None else _events(min(st[x] if isinstance(st.get(x), int) else st["since"] for x in mine), now)
        since = [e for e in evs if e.get("t", 0) > last]
        if budget(d, since) >= THRESHOLD:
            out.append((d, "past its threshold"))
        elif since and now - last >= WEEK:
            out.append((d, "a week since the last"))
    return out


def started(dreamer, now):
    _save_cadence({**cadence_state(), dreamer: now})


def start(dreamer, why):
    """Starts a dream: tells the dreamer's live Guide, else starts it as its archetype with the word to dream."""
    from . import archetypes, templates
    from .settings import start_folder
    text = f"Dream now ({why}): one pass of your concern."
    ls = (base.hc_json("ls", "--label", f"ouroboros.dreamer={dreamer}") or {}).get("terminals") or []
    live = next((t["address"] for t in ls if t.get("state") == "live" and "/" not in t["address"]), None)
    if live:
        from .machines import tell
        tell(live, text)
        return live
    one = archetypes.guide_template(None, name=dreamer)
    try:
        r = base.run(["hc", "run", "--bg", "--json", "--keep", "--no-parent", "--cwd", start_folder(),
                      "--label", "ouroboros.role=coordinator", "--label", f"ouroboros.stream={STREAM}",
                      "--label", f"ouroboros.dreamer={dreamer}",
                      one or "assistant", text])
    finally:
        if one:
            os.remove(os.path.join(templates.TEMPLATES, f"{one}.md"))
    if r.returncode != 0:
        raise Fail(f"{dreamer} didn't start: {(r.stderr or r.stdout).strip() or 'hc failed'}")
    return dreamer
