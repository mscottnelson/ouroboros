"""Adopt: the person's own Claude Code and Codex sessions on this machine become tasks that resume them
(`sessions` lists them, `adopt` takes one). Only each CLI's documented resume (`claude --resume <id>`,
`codex resume <id>`) and the transcripts it writes are used."""

import glob
import json
import os
import re
import shutil

from .base import Fail, HOME, hc_json, now, run, WHERE
from .output import say
from .sessions import _words, claude_homes, subagent_rollout

DAYS = 14             # sessions last active this recently are offered
TITLE_MAX = 30
TAIL = 512 * 1024     # Claude Code appends its titles as it goes: the newest is near the end
SID = re.compile(r"^[0-9A-Za-z][0-9A-Za-z-]{7,79}$")


def codex_home():
    return os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex")


def short_title(text, cap=TITLE_MAX):
    """A task title from a session's title or first prompt: one line, at most `cap` characters, cut at a word."""
    t = " ".join(re.sub(r"[`*_#>\[\]]", "", str(text or "")).split())
    if len(t) <= cap:
        return t
    cut = t[:cap - 1]
    cut = cut[:cut.rfind(" ")] if " " in cut[cap // 2:] else cut
    return cut.rstrip(" ,.;:-") + "…"


def _said(text):
    """A real prompt, not Claude Code's own markup (<command-name>, <local-command-stdout>, caveats)."""
    t = (text or "").strip()
    return "" if t.startswith("<") else t


def _claude(path):
    """One Claude Code transcript as an adoptable row, or None (a print-mode or SDK run, one continued in another
    session, or one with no prompt of the person's)."""
    sid = os.path.basename(path)[:-6]
    cwd = said = entry = None
    try:
        with open(path, errors="replace") as f:
            for i, line in enumerate(f):
                if i > 400 or (said and cwd):
                    break
                if '"cwd"' not in line and '"user"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                cwd = cwd or o.get("cwd")
                entry = entry or o.get("entrypoint")
                if o.get("type") == "user" and not o.get("isMeta") and not o.get("isSidechain") and not said:
                    said = _said(_words((o.get("message") or {}).get("content")))
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - TAIL))
            tail = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    if not said or not cwd or str(entry or "").startswith("sdk"):
        return None
    title = None
    for line in reversed(tail):
        if '"continued-in"' in line:
            return None
        if title is None and ('"custom-title"' in line or '"ai-title"' in line):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            title = o.get("customTitle") or o.get("aiTitle")
    return {"agent": "claude", "session": sid, "cwd": cwd, "title": title, "said": said, "log": path}


def _codex_names():
    """{session id: thread name} from Codex's session_index.jsonl (the newest name wins)."""
    names = {}
    try:
        with open(os.path.join(codex_home(), "session_index.jsonl"), errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("id") and o.get("thread_name"):
                    names[o["id"]] = o["thread_name"]
    except OSError:
        pass
    return names


def _codex(path, names):
    """One Codex rollout as an adoptable row, or None (an exec run, a subagent's, or one with no prompt)."""
    try:
        with open(path, errors="replace") as f:
            meta = json.loads(f.readline())
    except (OSError, ValueError):
        return None
    p = (meta.get("payload") or {}) if isinstance(meta, dict) and meta.get("type") == "session_meta" else {}
    if not p.get("id") or p.get("source") not in ("cli", "vscode") or subagent_rollout(path):
        return None
    if not p.get("cwd"):
        return None
    said = _codex_prompt(path)
    if not said:
        return None
    return {"agent": "codex", "session": p["id"], "cwd": p["cwd"], "title": names.get(p["id"]), "said": said, "log": path}


def _codex_prompt(path):
    """The person's first prompt in a rollout: its first user message that isn't Codex's own context (AGENTS.md
    instructions, <environment_context> and the like)."""
    try:
        with open(path, errors="replace") as f:
            for i, line in enumerate(f):
                if i > 200:
                    break
                if '"user"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                q = o.get("payload") or {}
                if o.get("type") == "response_item" and q.get("role") == "user":
                    w = _said(_words(q.get("content")))
                    if w and not w.startswith("# AGENTS.md instructions"):
                        return w
    except OSError:
        pass
    return ""


def _files(cut):
    """[(kind, path)] of transcripts written since `cut` (seconds)."""
    out = []
    for h in claude_homes():
        out += [("claude", f) for f in glob.glob(os.path.join(h, "projects", "*", "*.jsonl"))]
    out += [("codex", f) for f in glob.glob(os.path.join(codex_home(), "sessions", "*", "*", "*", "rollout-*.jsonl"))]
    keep = []
    for kind, f in out:
        try:
            at = os.path.getmtime(f)
        except OSError:
            continue
        if at >= cut:
            keep.append((kind, f, int(at * 1000)))
    return keep


def running():
    """Session ids an agent runs now: Claude Code's own record of each live process (<config>/sessions/<pid>.json),
    and every hc terminal's agent.session or ouroboros.resume label (Codex's, and any agent hc runs)."""
    out = set()
    for h in claude_homes():
        for j in glob.glob(os.path.join(h, "sessions", "*.json")):
            try:
                with open(j) as f:
                    d = json.load(f)
                os.kill(int(d.get("pid") or os.path.basename(j)[:-5]), 0)
            except PermissionError:
                pass   # alive, another user's
            except (OSError, ValueError, TypeError):
                continue
            if isinstance(d, dict) and d.get("sessionId"):
                out.add(d["sessionId"])
    out |= open_rollouts()
    try:
        rows = (hc_json("ls") or {}).get("terminals") or []
    except Exception:
        rows = []
    for k in rows:
        if k.get("state") != "live" or "claude" in str(k.get("agent") or ""):
            continue   # Claude Code's own records above cover it
        labels = (hc_json("get", k["address"]) or {}).get("labels") or {}
        if labels.get("agent.session"):
            out.add(labels["agent.session"])
        try:
            out.add(json.loads(labels.get("ouroboros.resume") or "{}").get("session"))
        except ValueError:
            pass
    out.discard(None)
    return out


ROLLOUT_ID = re.compile(r"/rollout-.*?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$")


def open_rollouts():
    """Session ids of the rollouts a Codex process holds open now (its terminal CLI, the IDE's or the app's), wherever
    it runs: Codex keeps its own session's rollout open (sessions.session_of)."""
    pids = [ln.split(None, 1)[0] for ln in run(["ps", "-axo", "pid=,comm="]).stdout.splitlines()
            if len(ln.split(None, 1)) == 2 and "codex" in os.path.basename(ln.split(None, 1)[1]).lower()]
    files = []
    for pid in pids:
        fd = f"/proc/{pid}/fd"
        if os.path.isdir(fd):
            for n in os.listdir(fd):
                try:
                    files.append(os.readlink(os.path.join(fd, n)))
                except OSError:
                    pass
    lsof = shutil.which("lsof") or shutil.which("/usr/sbin/lsof")
    if pids and not files and lsof:
        files = [ln[1:] for ln in run([lsof, "-p", ",".join(pids), "-Fn"]).stdout.split("\n") if ln.startswith("n")]
    return {m.group(1) for f in files if (m := ROLLOUT_ID.search(f))}


def adopted():
    """Session ids a task on this machine already holds: adopted, or run by one of its agents."""
    from .store import is_task_list, read_list, store_files
    out = set()
    for d in map(read_list, store_files()):
        if not is_task_list(d):
            continue
        for t in d.get("tasks") or []:
            out.add((t.get("adopted") or {}).get("session"))
            out.update(a.get("session") for a in t.get("agents") or [])
    out.discard(None)
    return out


def _inside(folder, path):
    folder, path = os.path.realpath(folder), os.path.realpath(path)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def space_for(cwd, spaces):
    """The space whose folder holds cwd most closely, not a home space (its folder is the home folder): (id, name),
    or (None, None) for a new one."""
    best = None
    for x in spaces:
        f = x.get("folder")
        if not f or os.path.realpath(f) == os.path.realpath(HOME) or not _inside(f, cwd):
            continue
        if not best or len(os.path.realpath(f)) > len(os.path.realpath(best["folder"])):
            best = x
    return (best["id"], best.get("name") or os.path.basename(best["folder"].rstrip("/"))) if best else (None, None)


def discover(days=DAYS, spaces=None):
    """The sessions to offer, newest first: [{agent, session, cwd, title, said, at, space, space_name}]."""
    spaces = _spaces() if spaces is None else spaces
    from .settings import read_settings
    tasks = (read_settings().get("everywhere") or {}).get("tasks") or {}
    roots = WHERE.worktree_roots(str(tasks.get("worktree_root") or "").strip() or None)
    skip = running() | adopted()
    names = None
    rows, homes = {}, {}
    for kind, f, at in _files(now() / 1000 - days * 86400):
        if kind == "codex":
            names = _codex_names() if names is None else names
            r = _codex(f, names)
        else:
            r = _claude(f)
        if not r or r["session"] in skip or not os.path.isdir(r["cwd"]) or any(_inside(x, r["cwd"]) for x in roots):
            continue
        if r["cwd"] not in homes:
            homes[r["cwd"]] = home_of(r["cwd"])
        if not homes[r["cwd"]]:
            continue
        r["at"] = at
        r["title"] = short_title(r["title"] or r["said"])
        r["said"] = " ".join(r["said"].split())[:300]
        r["space"], r["space_name"] = space_for(r["cwd"], spaces)
        if r["session"] not in rows or rows[r["session"]]["at"] < at:
            rows[r["session"]] = r
    return sorted(rows.values(), key=lambda r: -r["at"])


def home_of(cwd):
    """Whether a task can resume a session from cwd: a task runs in its folder's task folder (a repo's main checkout),
    and a session resumes only from its own folder, so a session in another worktree or a repo's subfolder can't be
    adopted (it would carry on in the main checkout)."""
    from .store import locate
    try:
        return os.path.realpath(locate(cwd)["folder"]) == os.path.realpath(cwd)
    except Exception:
        return False


def cmd_sessions(args):
    rows = discover(args.days if args.days else DAYS)
    for r in rows:
        r.pop("log", None)
    say(args, {"sessions": rows}, "\n".join(f"{r['agent']:6} {r['session']}  {r['title']}  ({r['cwd']})" for r in rows)
        or "No sessions to adopt.")


def find_session(agent, sid):
    """The adoptable row for one session, read from its transcript (refused when there is none)."""
    if not SID.match(sid or ""):
        raise Fail(f"{sid!r} isn't a session id.")
    where = [os.path.join(codex_home(), "sessions", "*", "*", "*", f"rollout-*{sid}.jsonl")] if agent == "codex" else \
        [os.path.join(h, "projects", "*", sid + ".jsonl") for h in claude_homes()]
    log = next((f for w in where for f in glob.glob(w)), None)
    r = (_codex(log, _codex_names()) if agent == "codex" else _claude(log)) if log else None
    if not r:
        raise Fail(f"No {'Codex' if agent == 'codex' else 'Claude Code'} session {sid} to adopt on this machine.")
    return r


def cmd_adopt(args):
    """A session becomes a task in its own folder (Review and Proof off) whose agent resumes it at once."""
    from .launch import launch, parent_for, resume_argv, space_for_folder
    from .output import view
    from .settings import bare, set_task, worker_argv
    from .store import open_store
    agent = args.agent or "claude"
    if agent not in ("claude", "codex"):
        raise Fail("--agent is claude or codex.")
    r = find_session(agent, args.session)
    if r["session"] in adopted():
        raise Fail("That session is a task already.")
    if r["session"] in running():
        raise Fail("That session is running now. Close it first, then adopt it.")
    if not home_of(r["cwd"]):
        raise Fail(f"That session ran in {r['cwd']}, inside another checkout or a subfolder of its repo: a task there would "
                   f"run in the repo's main folder instead. Resume it there yourself.")
    args.folder = r["cwd"]
    with open_store(args) as s:
        t = s.new(short_title(args.title or r["title"] or r["said"]), r["said"], "here")
        space = bare(args.space) if args.space else (space_for_folder(s.loc["folder"]) or space_for(r["cwd"], _spaces())[0])
        if space:
            t["space"] = bare(space)
        for k in ("review", "proof"):
            set_task(t, k, "off")
        t["adopted"] = {"agent": agent, "session": r["session"], "at": now()}
        argv = worker_argv(s, t, space, agent)
        t["state"], t["started"] = "running", now()
        a = launch(s, t, argv, space, None, parent=parent_for(None, space), resume=resume_argv(argv, r["session"], r["cwd"]))
        a["session"], a["log"] = r["session"], r["log"]
        v = view(s, t)
    say(args, {**v, "terminal": a["address"], "space": space}, f"{s.name(t)} adopted: {a['address']} resumes {agent} session {r['session']}")


def _spaces():
    from .launch import core_spaces
    try:
        return core_spaces()
    except Exception:
        return []
