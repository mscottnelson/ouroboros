"""Context, just in time (docs/ouroboros.md): one dispatcher, `ouroboros-task ouro-hook <event> --harness claude|codex`.

Every agent Ouroboros starts gets it on its own launch flags (hooks_argv: Claude Code's --settings, Codex's -c), never
in ~/.claude or ~/.codex. It reads the hook's JSON on stdin and answers with hookSpecificOutput.additionalContext, the
shape both harnesses take for these events. SessionStart gives bearings, read from the agent's terminal labels and its
task list, a worker's or helper's report contract (PINNED), and after compaction its archetype's identity paragraph.
PreToolUse gives the context rules a file or command calls up (rules.py); PostToolUse flags an edit to an
agent-workflow file and nudges a worker QUIET seconds without a status; after a failed tool (Claude Code's
PostToolUseFailure; Codex gives no exit code, so after any command) the rules whose `errors:` its output holds give their
remedy; Stop reads the report's Status line (partial and blocked set its task's Needs you, needs-input goes to its Guide)
and sweeps the turn for agent-workflow changes, adding nothing, and UserPromptSubmit gives what Stop found. The execution
policies (dreams.policy) tune three more: PreCompact names what the summary keeps (the task, the pinned report contract,
recent failures), PostToolUse cuts an oversized output to its policy's size and saves the whole, and Stop holds a
worker's first finish once when its policy says to (the one block it ever gives). Never a token count, budget or score: the
acting agent never sees a meter. At most CAP characters an answer. Each injection is a personal-analytics event and a
line in the context log, ids and numbers only.

The ouroboros-task entry runs entry() before any data move and before importing the rest (a hook can run on every tool
call): keep the imports at the top light, and anything heavier inside the function that needs it.
"""

import hashlib
import json
import os
import re
import shlex
import sys
import time

from . import base
from .base import ENTRY

EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop", "PreCompact")
# PostToolUseFailure: its PostToolUse runs after a failed command too. PreCompact: it takes no words there (codex 0.173.0's
# schema); its start after compaction gives the bearings and the pinned contract again, but no failures (it gives no exit
# code, so a failure can't be told from any output).
CODEX_LACKS = {"PostToolUseFailure", "PreCompact"}
# The tools each tool event is for (both harnesses read a matcher as a regex on the tool's name)
# (PostToolUse: every tool, for the status nudge)
MATCHERS = {"claude": {"PreToolUse": "Read|Edit|Write|MultiEdit|NotebookEdit|Bash"}, "codex": {"PreToolUse": "Bash|apply_patch"}}
TIMEOUT = 10        # seconds a harness waits on it; part of what Codex trusts, so it never changes per launch
MARK = " ouro-hook "
CAP = 2000          # characters one hook adds at most, well under both harnesses' caps (docs/ouroboros.md)
TITLE_MAX = 120
QUIET = 300         # seconds a worker goes without a status before PostToolUse nudges it
now = time.time
BYPASS = "--dangerously-bypass-hook-trust"
# A shell start's words with the hooks on, after the shell has expanded them; no ouroboros-task or any failure: as they
# were. The same line is core/clean-env.js HOOK_WRAP and service/restart.sh's hookwrap (tests keep them equal).
HOOK_WRAP = 'w=$(ouroboros-task _ouro-wrap -- "$@" 2>/dev/null) && [ -n "$w" ] && eval "set -- $w";'
# A Guide's start (command_line, guide=True) says who it is for and puts its MCP servers behind ouroboros-mcp (the managed
# set, docs/mcp-apps.md): the same lines as core/clean-env.js GUIDE_ROLE and MCP_WRAP (a test keeps them equal).
GUIDE_ROLE = "OUROBOROS_ROLE=guide; export OUROBOROS_ROLE;"
MCP_WRAP = 'w=$(ouroboros-mcp --wrap -- "$@" 2>/dev/null) && [ -n "$w" ] && eval "set -- $w";'


# ---- registration: on each launch, never in the agent's own config ---------------------------------------------

def hook_command(event, harness, entry=None):
    """The same words on every launch: Codex trusts a hook by its command and timeout, so the person trusts it once."""
    return f"{shlex.quote(entry or ENTRY)} ouro-hook {event} --harness {harness}"


def hook_groups(harness, entry=None):
    """{event: [matcher group]}, as both harnesses' hooks config holds them."""
    groups = {}
    for e in EVENTS:
        if harness == "codex" and e in CODEX_LACKS:
            continue
        m = MATCHERS.get(harness, {}).get(e)
        groups[e] = [{**({"matcher": m} if m else {}), "hooks": [{"type": "command", "command": hook_command(e, harness, entry),
                                                                   "timeout": TIMEOUT}]}]
    return groups


def _json(value):
    try:
        return json.loads(value)
    except ValueError:
        return None


def _read_settings(value, folder):
    """A --settings value as Claude Code takes it: JSON, else a file (relative to the agent's folder). None: unreadable."""
    got = _json(value)
    if got is None:
        try:
            with open(os.path.join(folder or os.getcwd(), os.path.expanduser(value))) as f:
                got = json.load(f)
        except (OSError, ValueError):
            return None
    return got if isinstance(got, dict) else None


def _settings_file(settings):
    """settings as a 0600 file in Ouroboros's private state, named by its content: what a person's settings file held
    stays out of the argv that herdr-core keeps and `ps` shows."""
    text = json.dumps(settings, sort_keys=True)
    d = os.path.join(base.WHERE.roots["state"], "agent-settings")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    p = os.path.join(d, hashlib.sha256(text.encode()).hexdigest()[:16] + ".json")
    if not os.path.isfile(p):
        tmp = f"{p}.{os.getpid()}.tmp"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text)
        os.replace(tmp, p)
    return p


def claude_settings(argv, change, folder=None):
    """Claude Code's argv with change(settings) applied to the --settings it honours, the last (measured: it reads only
    that one, docs/agents-and-terms.md), in that one's place; the earlier ones, which it ignores, dropped. None given:
    one added after the command. A last one it can't read: argv as it was. A file stays a file (_settings_file), and
    when that file can't be written, argv as it was: never its words inline."""
    out, at, last, i = [], None, None, 0
    while i < len(argv):
        w = argv[i]
        n = 1 if w.startswith("--settings=") else 2 if w == "--settings" and i + 1 < len(argv) else 0
        if n:
            last, at = (w[len("--settings="):] if n == 1 else argv[i + 1]), len(out)
        else:
            out.append(w)
        i += n or 1
    got = {} if last is None else _read_settings(last, folder)
    if got is None:
        return list(argv)
    change(got)
    value = json.dumps(got)
    if last is not None and _json(last) is None:
        try:
            value = _settings_file(got)
        except OSError:
            return list(argv)
    at = 1 if at is None else at
    return out[:at] + ["--settings", value] + out[at:]


def _without_ours(groups):
    """Matcher groups with this dispatcher's hooks taken out (another install's or an older entry's): ours goes back."""
    out = []
    for g in groups if isinstance(groups, list) else []:
        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
            g = {**g, "hooks": [h for h in g["hooks"] if not (isinstance(h, dict) and MARK in str(h.get("command", "")))]}
            if not g["hooks"]:
                continue
        out.append(g)
    return out


def add_claude_hooks(settings):
    """Ours into Claude Code settings, in place: launch.own_argv applies it with its own change, one file written. Beside
    PostToolUse hooks of the person's own (their --settings file), ours never cuts an output (_cut)."""
    hooks = dict(settings["hooks"]) if isinstance(settings.get("hooks"), dict) else {}
    for event, entry in hook_groups("claude").items():
        theirs = _without_ours(hooks.get(event))
        if event == "PostToolUse" and theirs:
            entry = [{**g, "hooks": [{**h, "command": h["command"] + " --no-cut"} for h in g["hooks"]]} for g in entry]
        hooks[event] = theirs + entry
    settings["hooks"] = hooks


def _toml(entry):
    """One hooks.<Event> matcher group as Codex's -c takes it (TOML inline tables; json.dumps quotes a string the same)."""
    head = f"matcher={json.dumps(entry['matcher'])}," if entry.get("matcher") else ""
    hooks = ",".join(f"{{type=\"command\",command={json.dumps(h['command'])},timeout={h['timeout']}}}" for h in entry["hooks"])
    return f"{{{head}hooks=[{hooks}]}}"


# One matcher group of ours inside a -c hooks.<Event> value, as _toml writes it (any entry path, any timeout), with the
# comma that joins it to the person's: the one after it (ours first; what follows the comma kept, a newline too), else
# the one before (an older launch's, last).
_OUR = (r'\{(?:matcher="(?:[^"\\]|\\.)*",)?hooks=\[\{type="command",command="(?:[^"\\]|\\.)*' + re.escape(MARK)
        + r'(?:[^"\\]|\\.)*",timeout=\d+\}\]\}')
_OUR_TOML = re.compile(rf"{_OUR}\s*,|\s*,\s*{_OUR}|{_OUR}")
_ARRAY = re.compile(r"\[(.*)\](\s*#[^\]\n]*)?", re.S)   # an array, maybe a comment after it


def _config_values(argv):
    """(index, prefix, value) of each -c / --config value in a Codex argv, however it is given."""
    for i in range(1, len(argv)):
        if argv[i - 1] in ("-c", "--config"):
            yield i, "", argv[i]
        elif argv[i].startswith("--config="):
            yield i, "--config=", argv[i][len("--config="):]


def _codex_hooks(argv):
    """Codex's argv with ours in each -c hooks.<Event>: an older one of ours taken out (a -c left holding nothing else
    goes), and ours first in the person's last -c for that key (the one Codex reads; a second -c on the key would
    replace it). First, its place never moves: Codex keys its trust by the group's index too. A value that isn't an
    array: ours in a -c before it, so theirs is the one read."""
    out = list(argv)
    for event, groups in hook_groups("codex").items():
        ours, key = ",".join(_toml(g) for g in groups), re.compile(rf"\s*hooks\.{event}\s*=\s*(.*?)\s*$", re.S)
        last, emptied = None, []
        for i, head, v in list(_config_values(out)):
            if key.match(v):
                bare = _OUR_TOML.sub("", v)
                rest = key.match(bare).group(1)
                if bare != v and re.fullmatch(r"\[\s*\]", rest):
                    emptied.append((i, head))
                else:
                    out[i], last = head + bare, (i, head, rest)
        array = last and _ARRAY.fullmatch(last[2])
        if array:
            inner, tail = array.group(1), array.group(2) or ""
            out[last[0]] = f"{last[1]}hooks.{event}=[{ours}{',' if inner.strip() else ''}{inner}]{tail}"
        for i, head in reversed(emptied):
            del out[i - (0 if head else 1):i + 1]
        if not array:
            out[1:1] = ["-c", f"hooks.{event}=[{ours}]"]
    return out


def codex_takes_bypass():
    """False only when this Codex's --help was read and doesn't list BYPASS (an older one refuses the flag and never
    starts). Help that couldn't be read keeps it: SHEP-569, a Full-access worker never stops at "Hooks need review"."""
    from .settings import codex_help
    text = codex_help()
    return text is None or BYPASS in text


def hooks_argv(argv, folder=None):
    """argv with the dispatcher on it for this launch: Claude Code's --settings, Codex's -c hooks.<Event> (and, in
    Full access, Codex's own trust bypass: a -c hook is a trust source of its own, as launch.codex_full_trust says for
    task workers). Once, however often a resume gives it again. A Codex with hooks off (a worker's read-only reviewer:
    settings.reviewer_command) and any other agent: as it was. folder: where the agent starts (a relative settings file)."""
    from .settings import agent_key, argv_perm
    k = agent_key(argv) if argv else None
    if k == "claude":
        return claude_settings(argv, add_claude_hooks, folder)
    if k != "codex" or any(a == "--disable" and b == "hooks" for a, b in zip(argv, argv[1:])):
        return list(argv)
    out = _codex_hooks(argv)
    if argv_perm(out) == "full" and BYPASS not in out and codex_takes_bypass():
        out[1:1] = [BYPASS]
    return out


def cmd_wrap(argv):
    """`ouroboros-task _ouro-wrap -- <argv>`: those words with the dispatcher on them, for a shell start's eval
    (HOOK_WRAP), run in the agent's folder."""
    argv = argv[1:] if argv[:1] == ["--"] else argv
    if not argv:
        return 1
    print(shlex.join(hooks_argv(argv, os.getcwd())))
    return 0


def reviewer_settings(entry=None, fast=None):
    """The hooks as a worker's Claude reviewer takes them, with its Fast setting when it has one: one inline --settings
    value (settings.reviewer_command), never a file, which anything that can write the store (the worker under review
    too) could swap between the allow-list's check and the reviewer reading it."""
    return json.dumps({"hooks": hook_groups("claude", entry), **({} if fast is None else {"fastMode": bool(fast)})})


def is_reviewer_settings(value):
    """Exactly reviewer_settings() for this ouroboros-task or an install's, at the install's fixed places (bin/ouroboros's
    SHARE and its ~/.local/bin link, or remote's zipapp there): what launch.REVIEWERS allows. Never a PATH lookup, which
    a ./ouroboros-task planted in the agent's own folder could answer."""
    bin_ = os.path.join("mods", "tasks", "bin", "ouroboros-task")
    places = {ENTRY, os.path.join(base.SHARE, bin_), os.path.join(base.HOME, ".local", "share", "ouroboros", bin_),
              os.path.join(base.HOME, ".local", "bin", "ouroboros-task")}
    return value in {reviewer_settings(p, fast) for p in places for fast in (None, True, False)}


_OPS = "();<>|&\n"   # a shell's operators and its newline: more than one plain command
_RESERVED = {"!", "{", "}", "[[", "case", "coproc", "for", "function", "if", "select", "time", "until", "while"}


def _shell_words(line, comments):
    lex = shlex.shlex(line, posix=True, punctuation_chars=_OPS)
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t", True, "#" if comments else ""
    return list(lex)


def command_line(cmd, guide=False):
    """A template's command, which a shell runs, with the hooks put on after the shell has expanded its words: `set --
    <cmd>; HOOK_WRAP exec "$@"`, the form core/clean-env.js uses (wrappedCommand). One that is more than a plain
    command (an operator, a comment, a newline, a reserved word, exec's own options, a variable set first): as it was.
    An operator inside quotes reads as one too, and $'…' or a backquote (shlex reads them otherwise than a shell): left
    as it was, never wrapped wrong. guide: a Guide's start, which also says OUROBOROS_ROLE=guide first and has its MCP
    servers wrapped after the hooks (GUIDE_ROLE, MCP_WRAP)."""
    words = re.sub(r"^\s*exec\s+(?=[^-\s])", "", cmd).strip()
    if re.search(r"\$'|`", words):
        return cmd
    try:
        tokens = _shell_words(words, True)
        plain = tokens == _shell_words(words, False)
    except ValueError:
        return cmd
    if (not tokens or not plain or tokens[0] in _RESERVED | {"exec"} or re.match(r"[A-Za-z_]\w*=", tokens[0])
            or any(t and set(t) <= set(_OPS) for t in tokens)):
        return cmd
    hooks = HOOK_WRAP.replace("ouroboros-task", shlex.quote(ENTRY), 1)
    if guide:
        return f'{GUIDE_ROLE} set -- {words}; {hooks} {MCP_WRAP} exec "$@"'
    return f'set -- {words}; {hooks} exec "$@"'


# ---- who the agent is ------------------------------------------------------------------------------------------

def task_of(key):
    """A task by its label's key (<slug>#<id>), read from its list without the lock: {ref, title, space, archetype,
    archetype_version}, or {}."""
    from .store import auto_prefix, is_task_list, read_list
    slug, _, num = (key or "").rpartition("#")
    if not slug or not num.isdigit():
        return {}
    d = read_list(os.path.join(base.STORE, slug + ".json"))
    t = next((x for x in d["tasks"] if isinstance(x, dict) and x.get("id") == int(num)), None) if is_task_list(d) else None
    if not t:
        return {}
    prefix = d.get("prefix") or auto_prefix(os.path.basename(d["folder"]))
    return {"ref": f"{prefix}-{t['id']}", "title": t.get("title"), "space": t.get("space"), "kind": t.get("kind"),
            "archetype": t.get("archetype"), "archetype_version": t.get("archetype_version")}


def who(terminal, k=None):
    """The agent in `terminal` (k: its hc get, when read already) from its labels: {kind (guide | worker | helper), space,
    space_name, task, title, guide, archetype, version}, or {} for none of Ouroboros's (or outside Herdr)."""
    from .base import hc_json
    from .settings import ASSISTANT_TEMPLATES, bare
    from . import archetypes
    k = k if k is not None else hc_json("get", terminal) if terminal else None
    if not k:
        return {}
    labels = k.get("labels") or {}
    if labels.get("ouroboros.role") == "coordinator" or k.get("template") in ASSISTANT_TEMPLATES:
        space = bare(labels.get("ouroboros.coordinator.space") or labels.get("ouroboros.space"))
        stream, dreamer = labels.get("ouroboros.stream"), labels.get("ouroboros.dreamer")   # a dreamer: one of its Guides
        w = {"kind": "guide", "space": space, "stream": stream, "lead": bool(stream) and not dreamer,
             "archetype": dreamer or ("lead" if stream else archetypes.guide_name(space) or "guide")}
    elif labels.get("ouroboros.task"):
        t = task_of(labels["ouroboros.task"])
        w = {"space": bare(labels.get("ouroboros.task.space") or t.get("space")), "task": t.get("ref"), "title": t.get("title"),
             "key": labels["ouroboros.task"], "task_kind": t.get("kind")}
        mine = t.get("archetype") or "worker"
        if labels.get("ouroboros.role") in ("reviewer", "helper"):
            try:
                pair = archetypes.compose(mine)["settings"].get("pairs")
            except archetypes.Fail:
                pair = None
            w.update(kind="helper", archetype=pair or "reviewer")
        else:
            w.update(kind="worker", archetype=mine, version=t.get("archetype_version"), guide=k.get("parent"))
    else:
        return {}
    try:
        w["version"] = w.get("version") or archetypes.compose(w["archetype"])["version"]
    except archetypes.Fail:
        w.pop("archetype")
    from .launch import core_spaces
    from .streams import stream_of, streams
    w["space_name"] = next((x.get("name") for x in core_spaces() if x["id"] == w.get("space")), None)
    st = next((s for s in streams() if s["id"] == w.get("stream")), None) if w.get("stream") else stream_of(w.get("space"))
    if st:
        w.update(stream=st["id"], stream_name=st.get("name") or st["id"])
    return {f: v for f, v in w.items() if v}


def bearings(w):
    """Where the agent is, in a few plain words. Never a meter (docs/ouroboros.md "No meters in a worker's prompt")."""
    if not w:
        return ""
    space = w.get("space_name") or w.get("space")
    where = f" in the space {space}" if space else ""
    title = str(w.get("title") or "")
    title = title if len(title) <= TITLE_MAX else title[:TITLE_MAX - 1].rstrip() + "…"
    task = (f'the task "{title}" ({w["task"]})' if title else f"the task {w['task']}") if w.get("task") else "a task"
    stream = w.get("stream_name") or w.get("stream")
    if w.get("lead"):
        head = f"You are the lead Guide of the stream {stream}."
    elif w["kind"] == "guide":
        head = (f"You are the Guide of the space {space}" if space else "You are a Guide") + (f", in the stream {stream}." if stream else ".")
    elif w["kind"] == "helper":
        head = f"You are a helper on {task}{where}, started by its worker."
    else:
        head = f"You work on {task}{where}" + (f", for its Guide ({w['guide']})" if w.get("guide") else "") + "."
    arch = f" You started as the {w['archetype']} archetype, version {w['version']}." if w.get("archetype") else ""
    if w.get("now") and w["now"] != w.get("version"):
        arch += f" Its words below are its version {w['now']}, as it is now."
    mem = " Stream memory: `ouroboros-task memory add|find`." if w["kind"] == "guide" and stream else ""
    return "Bearings: " + head + arch + mem


# ---- the dispatcher --------------------------------------------------------------------------------------------

# A worker's and a helper's at every start: what its last message ends with, and when to stop trying (agentic-dev-
# configs' B4). Stop checks the line; under 2,000 characters with the bearings.
PINNED = ("Report contract: end your final message with a line `Status: done|partial|blocked|needs-input after <n> "
          "passes: <reason>` (before any <hc suggest/>): done, exit test passed (evidence); partial, stopped short "
          "(say what remains); blocked, needs what is outside your scope; needs-input, a question for your Guide above "
          "it, no card. No line: partial.\n"
          "Stall rule: same failure after two different fixes, or 3 fix rounds: stop, report partial.")
MISSING = ("Your last message ended without its Status line, so it counts as partial. End each report with one line of "
           "its own: `Status: done|partial|blocked|needs-input after <n> passes: <reason>`.")
WORKERS = ("worker", "helper")
QUESTION_MAX = 2000   # of a needs-input report's message, sent on to its Guide
NUDGE = ("Five minutes without a status: run your `ouroboros-task status` command with what you're doing now, "
         "--done and --left.")
HOLD = ("Before you finish: go back over each decision you took on your own that you would otherwise have asked about. "
        "Check it against the brief and the code, fix what was wrong, then end with your report again.")
FAILURES = 6         # a session keeps this many failures for its compaction summary, at most (dreams.BOUNDS)
OUTPUT_DAYS = 7      # a saved whole output is kept this long
NO_CUT = ("Read",) + ("Edit", "Write", "MultiEdit", "NotebookEdit")   # a file's words: the agent pages them itself


def _who(st):
    """The agent of this session, kept in its state from its start (no hc call on every tool)."""
    if "who" not in st:
        st["who"] = who(os.environ.get("HC_TERMINAL_ID"))
    return st["who"]


def _fired(data):
    """Where a session keeps the rules it was given: a subagent (agent_id) has its own context, so its own list."""
    a = data.get("agent_id")
    return f"fired:{a}" if isinstance(a, str) and a else "fired"


def _flag(st, w, hits):
    """Agent-workflow files changed: noted for the session once each and kept on the task for its helpers."""
    flagged = st.setdefault("flagged", [])
    new = [h for h in hits if h not in flagged]
    flagged += new
    if new and w.get("key"):
        from . import rules
        with rules.task(w["key"]) as t:
            t["workflow"] = sorted(set(t.get("workflow") or []) | set(new))
    return new


def _plans(w):
    """L6: a Guide's open plans, named only; a graph that doesn't answer in time leaves the line out."""
    if w.get("kind") != "guide":
        return ""
    from . import plan
    try:
        return plan.bearings(w.get("space"))
    except Exception:  # the graph never holds up a start
        return ""


def _scope(w):
    """A Guide's tasks from the graph's subtree of its node; Okeanos's, a summary across streams (scope.py)."""
    from . import scope
    return scope.line(w, os.environ.get("HC_TERMINAL_ID"))


def session_start(data, harness="claude"):
    """-> (who, pieces): bearings; a worker's or helper's report contract; a helper's word on the agent-workflow files
    its task's work changed; after compaction the archetype's identity paragraph; a Guide's open plans and its scope's
    tasks. Only the archetype's present words are kept, so when they changed since launch the bearings name the version
    given."""
    from . import archetypes, rules
    from .settings import agent_label_repairs
    tid = os.environ.get("HC_TERMINAL_ID")
    k = base.hc_json("get", tid) if tid else None
    w = who(tid, k or {})
    fix = agent_label_repairs(k.get("labels") or {}, harness) if w else []
    if fix:   # a session started any way at all (a template, a helper of its own) names its agent once, in both labels
        try:
            base.run(["hc", "label", tid, *fix])
        except Exception:   # a label never holds up a start
            pass
    ident = ""
    if data.get("source") == "compact" and w.get("archetype"):
        ident = archetypes.identity(w["archetype"])
        try:
            w["now"] = archetypes.compose(w["archetype"])["version"] if ident else None
        except archetypes.Fail:
            ident = ""
    if data.get("source") in (None, "startup"):
        rules.prune()
        _prune_outputs()
    with rules.session(data.get("session_id")) as st:
        st["who"] = w
        if data.get("source") in ("compact", "clear"):
            for k in [k for k in st if k.startswith("fired")]:   # their words left the context with it
                del st[k]
        if w.get("kind") == "worker":
            st.setdefault("said", now())
        if w.get("kind") in WORKERS and data.get("cwd") and "start" not in st:   # a Claude reviewer has Bash: not read-only
            st["start"] = rules.git_start(data["cwd"])
            rules.own_start(data.get("session_id"))
    with rules.task(w.get("key") if w.get("kind") == "helper" else None) as t:
        changed = t.get("workflow") or []
    pieces = [("bearings", bearings(w)), ("pinned", PINNED if w.get("kind") in WORKERS else ""),
              ("workflow", f"Agent-workflow files changed during this task's work: {', '.join(changed)}. Review those "
                           "changes as such: they are flagged, and never ride along with other work. One outside the "
                           "repo may be another program's doing." if changed else ""),
              ("identity", "Who you are, again: " + ident if ident else ""),
              ("plans", _plans(w)),
              ("scope", _scope(w))]
    return w, [(r, t, None) for r, t in pieces if t]


def pre_tool(data, harness):
    """The context rules a file or command calls up, by layer, each once a session (rules.py)."""
    from . import rules
    paths, command = rules.touched(data.get("tool_name"), data.get("tool_input"))
    if not any(paths) and not command:
        return {}, []
    with rules.session(data.get("session_id")) as st:
        w = _who(st)
        st["top"] = st.get("top") or rules.top(data.get("cwd"))
        fired = set(st.get(_fired(data)) or [])
    found = rules.matching(rules.sources(w, st["top"], harness), paths, command, data.get("cwd"), st["top"])
    return w, [(r["id"], rules.words(r, others), r["layer"]) for r, others in found if r["id"] not in fired]


def _ran(data):
    """The tool succeeded, as far as its response says (Codex runs PostToolUse after a failed command too; the exit
    code's key is ASSUMED)."""
    r = data.get("tool_response")
    code = next((r[k] for k in ("exit_code", "exitCode") if k in r), 0) if isinstance(r, dict) else 0
    return code in (0, None)


def post_tool(data, harness):
    """An edit to an agent-workflow file: flagged for review, never reverted. A worker QUIET seconds past its last
    status (or its start): nudged once, and the clock starts again."""
    from . import rules
    paths, command = rules.touched(data.get("tool_name"), data.get("tool_input"))
    with rules.session(data.get("session_id")) as st:
        w = _who(st)
        nudge = []
        if w.get("kind") == "worker":
            t = now()
            if command and _ran(data) and any(rules.calls(s, "ouroboros-task status") for s in rules.segments(command)):
                st["said"] = t
            elif t - st.setdefault("said", t) >= QUIET and not data.get("agent_id"):   # a subagent has no brief
                st["said"], nudge = t, [("status-nudge", NUDGE, None)]
        cut = _cut(st, w, data) if harness == "claude" and data.get("tool_name") not in NO_CUT else None
        new = []
        if data.get("tool_name") in rules.EDITS:
            st["top"] = st.get("top") or rules.top(data.get("cwd"))
            new = _flag(st, w, rules.workflow(paths, data.get("cwd"), st["top"]))
    r = data.get("tool_response")
    if harness == "codex" and command and not (isinstance(r, dict) and _ran(data)):   # no exit code: any output
        nudge += _remedies(data, harness, _output(r))[1]
    more = {"hookSpecificOutput": {"updatedToolOutput": cut}} if cut is not None else {}
    if cut is not None:
        rules.log("cut", hook="PostToolUse", session=data.get("session_id"), task=w.get("task"), kind=w.get("kind"),
                  agent=harness)
    if not new:
        return w, nudge, more
    rules.log("workflow", hook="PostToolUse", n=len(new), session=data.get("session_id"), task=w.get("task"),
              kind=w.get("kind"), agent=harness)
    return w, [("workflow", f"{', '.join(new)}: an agent-workflow file. The edit is flagged for review (never undone): "
                            "keep it in a commit of its own and name it in your report.", None)] + nudge, more


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from _strings(x)


def _shrunk(v, share, note):
    """v with each long string cut to its share of the policy's size, the note after it; the shape kept."""
    if isinstance(v, str):
        return v[:share(v)] + note if len(v) > share(v) else v
    if isinstance(v, dict):
        return {k: _shrunk(x, share, note) for k, x in v.items()}
    if isinstance(v, list):
        return [_shrunk(x, share, note) for x in v]
    return v


def _cut(st, w, data):
    """An output over its policy's size (dreams.policy "output"): saved whole (0600, OUTPUT_DAYS), and the tool's own
    response with every string cut to its share of that size, the path given. None when it fits or the policy is off.
    Claude Code's updatedToolOutput takes the tool's own shape (measured with 2.1.336: a plain string for Bash was
    ignored), and it runs beside the person's own PostToolUse hooks on the original output, so a redaction of theirs
    would lose to this cut: hence off as shipped, the person's alone to turn on, and never with hooks of theirs."""
    from . import dreams, rules
    r = data.get("tool_response")
    if re.search(r'"(?:isImage|type)": (?:true|"image")', json.dumps(r)):   # a picture's data cut is no picture
        return None
    texts = list(_strings(r))
    total = sum(map(len, texts))
    if total <= dreams.BOUNDS["output"][1]:
        return None
    size = dreams.policy(w)["output"]
    if not size or total <= size or data.get("no_cut") or _their_post_hooks(data.get("cwd")):
        return None
    full = [t for t in texts if t]
    whole = full[0] if len(full) == 1 else json.dumps(r, indent=1, ensure_ascii=False)
    st["cuts"] = st.get("cuts", 0) + 1
    d = rules._state("outputs")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)   # makedirs' mode is only for a folder it makes
    path = os.path.join(d, f"{rules._key(data.get('session_id'))}-{st['cuts']}.txt")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(whole)
    note = f"\n[Cut by Ouroboros: {total} characters in all; the whole output is at {path}]"
    return _shrunk(r, lambda t: max(1, size * len(t) // total), note)


MANAGED = ("/Library/Application Support/ClaudeCode/managed-settings.json", "/etc/claude-code/managed-settings.json")


def _posts(d):
    """Whether a settings or hooks file's map names PostToolUse hooks (at its top, as a plugin.json's inline hooks may)."""
    return isinstance(d, dict) and any(isinstance(h, dict) and h.get("PostToolUse") for h in (d.get("hooks"), d))


def _their_post_hooks(cwd):
    """Whether the person has PostToolUse hooks Claude Code may run: in its settings (user, the folder's, managed) or an
    installed plugin's (hooks/hooks.json, or what its plugin.json names; every cached version: more than it runs, never
    fewer). Their own --settings file is told at launch (add_claude_hooks). Read only, as MCP Apps reads them
    (docs/agents-and-terms.md); a file that can't be read counts as hooks, never as none."""
    import glob
    from . import rules
    conf = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    folders = dict.fromkeys(f for f in (cwd, rules.top(cwd) if cwd else None) if f)
    plugins = os.path.join(glob.escape(conf), "plugins", "cache", "*", "*", "*")
    paths = [os.path.join(conf, "settings.json"), *MANAGED,
             *(os.path.join(f, ".claude", n) for f in folders for n in ("settings.json", "settings.local.json")),
             *glob.glob(os.path.join(plugins, "hooks", "hooks.json"))]
    for m in glob.glob(os.path.join(plugins, ".claude-plugin", "plugin.json")):
        paths.append(m)
        try:
            with open(m, encoding="utf-8") as f:
                named = json.load(f).get("hooks")
        except (OSError, ValueError, AttributeError):
            return True
        root = os.path.dirname(os.path.dirname(m))
        paths += [os.path.join(root, x) for x in ([named] if isinstance(named, str) else named if isinstance(named, list) else [])
                  if isinstance(x, str)]
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return True
        if _posts(d):
            return True
    return False


def _prune_outputs():
    from . import rules
    d, cut = rules._state("outputs"), time.time() - OUTPUT_DAYS * 86400
    try:
        for e in os.scandir(d):
            if e.stat().st_mtime < cut:
                os.remove(e.path)
    except OSError:
        pass


def _failed(st, data, error):
    """A failed tool, kept for the compaction summary: what ran and a fixed category, the last FAILURES. Never its
    output: PreCompact's words are the summary's instructions, and a page, a file or a dependency writes what a tool
    prints."""
    from . import rules
    paths, command = rules.touched(data.get("tool_name"), data.get("tool_input"))
    what = command or ", ".join(p for p in paths if p) or data.get("tool_name") or "a tool"
    code = re.match(r"\s*Exit code (\d{1,3})\b", str(error or ""))   # Claude Code's Bash error starts so
    st["failures"] = (st.get("failures") or [])[-(FAILURES - 1):] + [{"what": " ".join(str(what).split())[:120],
                                                                      "code": int(code[1]) if code else None}]


def _failures(st, w):
    """The recent failures as words, as many as the agent's policy keeps; "" for none."""
    from . import dreams
    n = dreams.policy(w)["failures"]
    fs = (st.get("failures") or [])[-n:] if n else []
    clean = lambda x: " ".join(str(x).replace("`", "'").split())  # noqa: E731
    return ("Recent failures, most recent last:\n" + "\n".join(
        f"- `{clean(f['what'])}` failed" + (f" (exit code {f['code']})" if isinstance(f.get("code"), int) else "")
        for f in fs)) if fs else ""


def pre_compact(data, harness):
    """What the compaction summary must keep (Claude Code takes the words as its instructions): the task, the pinned
    report contract word for word, and the recent failures its policy keeps. Mechanism keeps the first two."""
    from . import rules
    with rules.session(data.get("session_id")) as st:
        w = _who(st)
        failed = _failures(st, w)
    task = f'the task, {w["task"]} "{w.get("title") or ""}"' if w.get("task") else ""
    pinned = PINNED if w.get("kind") in WORKERS else ""
    if not (pinned or failed):
        return w, []
    pieces = [("compact-task", f"When you summarize, keep {task or 'what you were asked to do'}" +
                               (", and these lines word for word:" if pinned else ".")),
              ("pinned", pinned), ("failures", failed)]
    return w, [(r, t, None) for r, t in pieces if t]


def _output(r):
    """A tool response's words: Codex's is a string (codex 0.173.0); a dict's keys are a guess."""
    if isinstance(r, dict):
        return "\n".join(str(r[k]) for k in ("output", "aggregated_output", "stdout", "stderr", "error") if r.get(k))
    return r if isinstance(r, str) else ""


def _remedies(data, harness, output):
    """The remedies a failed tool's output calls up, each once a session (rules.py's errors:)."""
    from . import rules
    _, command = rules.touched(data.get("tool_name"), data.get("tool_input"))
    with rules.session(data.get("session_id")) as st:
        w = _who(st)
        st["top"] = st.get("top") or rules.top(data.get("cwd"))
        fired = set(st.get(_fired(data)) or [])
    found = rules.remedies(rules.sources(w, st["top"], harness), command, output)
    return w, [(r["id"], rules.words(r, o), r["layer"]) for r, o in found if r["id"] not in fired]


def post_failure(data, harness):
    """Claude Code's word that a tool failed (`error`: its output): the known remedies for it, unless the person
    interrupted it."""
    if data.get("is_interrupt"):
        return {}, []
    from . import rules
    with rules.session(data.get("session_id")) as st:
        _failed(st, data, data.get("error"))
    return _remedies(data, harness, data.get("error"))


def stop(data, harness):
    """A worker's or helper's turn ends: its Status line read into the context log (a worker's moves its task), and the turn swept for
    agent-workflow changes. Adds nothing to the context; what it found waits for the next prompt. Its one block: a worker
    whose policy holds a finish has its first `done` held once, to revisit its own decisions (HOLD)."""
    from . import rules
    with rules.session(data.get("session_id")) as st:
        w = _who(st)
        if w.get("kind") == "guide":   # a reply's own words call up a rule (replies:), given at the next prompt
            st["top"] = st.get("top") or rules.top(data.get("cwd"))
            found = rules.replied(rules.sources(w, st["top"], harness), data.get("last_assistant_message"))
            st["replied"] = [r["id"] for r, _ in found]   # this turn's; one the cap left out waits for the next prompt
        if w.get("kind") not in WORKERS:
            return w, []
        state, passes = rules.status(data.get("last_assistant_message"))
        if state == "done" and w.get("kind") == "worker" and not data.get("stop_hook_active") and not st.get("held"):
            from . import dreams
            if dreams.policy(w)["hold"]:
                st["held"] = True
                rules.log("report", hook="Stop", state="held", passes=passes, session=data.get("session_id"),
                          task=w.get("task"), kind=w.get("kind"), agent=harness)
                return w, [], {"decision": "block", "reason": HOLD}
        rules.log("report", hook="Stop", state=state or "missing", passes=passes, session=data.get("session_id"),
                  task=w.get("task"), kind=w.get("kind"), agent=harness)
        notes = st.setdefault("notes", [])
        if not state:
            notes.append(MISSING)
        elif w.get("kind") == "worker" and w.get("key"):
            _exit(w, state, data.get("last_assistant_message"))
        new = _flag(st, w, rules.swept(st["start"], data.get("session_id"))) if "start" in st else []
        if new:
            rules.log("workflow", hook="Stop", n=len(new), session=data.get("session_id"), task=w.get("task"),
                      kind=w.get("kind"), agent=harness)
            inside = [p for p in new if not p.startswith(("/", rules.LOST))]
            outside = [p for p in new if p not in inside]
            if inside:
                notes.append(f"Agent-workflow files changed this turn: {', '.join(inside)}. They are flagged for review "
                             "(nothing was undone): keep them in a commit of their own and name them in your report.")
            if outside:   # the home is shared: anything on the machine may have done it
                notes.append(f"Agent-workflow files outside the repo changed during this turn: {', '.join(outside)}. "
                             "They are flagged for review (nothing was undone). If you changed them, name them in your "
                             "report; if not, say they weren't yours.")
    return w, []


def _exit(w, state, said):
    """The report moves its task (commands.exit_state): its reason, and for needs-input the question before it."""
    from . import commands
    lines = [x for x in str(said or "").splitlines() if not re.fullmatch(r"\s*<hc\b[^>]*/>\s*", x)]
    while lines and not lines[-1].strip():
        lines.pop()
    m = re.search(r"pass(?:es)?: (.+)$", lines[-1].strip().strip("*`_")) if lines else None
    reason = m.group(1).strip() if m else ""
    question = "\n".join(lines[:-1]).strip()[-QUESTION_MAX:]
    try:
        commands.exit_state(w["key"], state, reason, question, w.get("space") or w.get("guide"))
    except Exception:   # a busy list or a gone folder: the report is still logged
        pass


def prompt(data, harness):
    """What Stop found, once; then the rules the last reply called up (replies:) and whose when: words the message holds, and the memory it matches, each once
    a session."""
    from . import rules
    with rules.session(data.get("session_id")) as st:
        notes, st["notes"] = st.get("notes") or [], []
        replied = set(st.get("replied") or [])
        w = _who(st)
        st["top"] = st.get("top") or rules.top(data.get("cwd"))
        fired = set(st.get(_fired(data)) or [])
    found = rules.sources(w, st["top"], harness)
    found = rules.resolve(found, lambda r: r["id"] in replied or rules.asks(r, data.get("prompt")))
    return w, [("note", n, None) for n in notes] + [(r["id"], rules.words(r, o), r["layer"]) for r, o in found
                                                    if r["id"] not in fired] + memory(w, st["top"], data.get("prompt"), fired)


def _long(text):
    return {x for x in re.findall(r"\w+", str(text or "").casefold()) if len(x) > 3}


def memory(w, top, message, fired):
    """3.6: the stream's and then the sidecar's memory entries the message matches, each once a session (keyed by a
    hash of its id, so no words reach the logs). An entry matches on two of its longer words (all, when it has fewer).
    The graph gets HOOK_WAIT in all and never holds up the prompt."""
    from . import graph, sidecars
    want, out, g = _long(message), [], None
    try:
        scopes = [(s, layer) for s, layer in ((f"stream:{w['stream']}" if w.get("stream") else None, "stream"),
                                              (sidecars.memory_scope(top), "sidecar")) if s]
        if not want or not scopes:
            return []
        g, end = graph.client(), time.monotonic() + graph.HOOK_WAIT
        for scope, layer in scopes:   # the graph ranks on the long words only; given ones still take its slots
            a = graph.ask(g, {"op": "memory", "scope": scope, "text": " ".join(sorted(want)), "limit": 20 + len(fired)},
                          max(0.0, end - time.monotonic())) or {}
            for n in a.get("nodes") or []:
                has, key = _long(n.get("text")), "memory:" + hashlib.sha1(str(n.get("id")).encode()).hexdigest()[:12]
                if key not in fired and has and len(has & want) >= min(2, len(has)):
                    out.append((key, f"{layer.capitalize()} memory: {n['text']}", layer))
    except Exception:   # a provider that breaks the contract costs the memory, not the rules
        pass
    finally:
        if isinstance(g, graph.Client):
            g.close()
    return out


HANDLERS = {"SessionStart": session_start, "UserPromptSubmit": prompt, "PreToolUse": pre_tool, "PostToolUse": post_tool,
            "PostToolUseFailure": post_failure, "Stop": stop, "PreCompact": pre_compact}


def fit(pieces, cap=CAP):
    """Pieces (rule, text, ...) in priority order: the most that fit in cap characters, the lowest left out first and
    how many said; a first piece too long on its own is cut. -> (kept, note)"""
    def note(n):
        return f"({len(pieces) - n} more left out here.)" if n < len(pieces) else ""
    for n in range(len(pieces), 0, -1):
        if len("\n\n".join([p[1] for p in pieces[:n]] + ([note(n)] if note(n) else []))) <= cap:
            return pieces[:n], note(n)
    if not pieces:
        return [], ""
    rule, text, *rest = pieces[0]
    room = cap - (len(note(1)) + 2 if note(1) else 0) - 1
    return [(rule, text[:room].rstrip() + "…", *rest)], note(1)


def log(event, rule, text, data, w, harness, layer=None):
    """One injection, as personal analytics keeps it (when it is on) and in the context log: ids and numbers, never
    the words."""
    from . import analytics, rules
    ids = dict(hook=event, rule=rule, session=data.get("session_id"), task=w.get("task"), space=w.get("space"),
               kind=w.get("kind"), agent=harness, n=len(text))
    if layer == "repo":   # a repo's rule names are its own words
        ids["rule"] = "repo:" + rules._key(rule)[:12]
    analytics.record("context.injected", **ids)
    rules.log("injected", layer=layer, **ids)


def seed(hook, text, name=None, version=None, **ids):
    """A seed's size in the context log (5.2 Seed sizes; a rule's is its "injected" row): ids and numbers, never the
    words."""
    from . import rules
    rules.log("seed", hook=hook, n=len(text), archetype=f"{name}@{version}" if name and version else None, **ids)


def answer(event, data, harness):
    """The hook's stdout for this event, "" for nothing to add. PreCompact's is plain words (Claude Code's compaction
    instructions); a handler's third value is the answer's other fields (a Stop hold, a cut output)."""
    if event not in HANDLERS:
        return ""
    w, pieces, *other = HANDLERS[event](data, harness)
    other = other[0] if other else {}
    kept, more = fit(pieces, CAP)
    if not kept:
        return _with(event, other) if other else ""
    for rule, text, layer in kept:
        log(event, rule, text, data, w, harness, layer)
    if any(layer for _, _, layer in kept):   # a rule's words, not a note's
        from . import rules
        with rules.session(data.get("session_id")) as st:
            k = _fired(data)
            st[k] = sorted(set(st.get(k) or []) | {r for r, _, layer in kept if layer})
    words = "\n\n".join([p[1] for p in kept] + ([more] if more else []))
    if event == "SessionStart":
        seed(event, words, w.get("archetype"), w.get("version"), session=data.get("session_id"), task=w.get("task"),
             space=w.get("space"), kind=w.get("kind"), agent=harness)
    if event == "PreCompact":
        return words
    return _with(event, other, additionalContext=words)


def _with(event, other, **more):
    """The answer's JSON: its other fields, hookSpecificOutput always naming its event (Claude Code refuses one that
    doesn't)."""
    spec = {"hookEventName": event, **more, **other.get("hookSpecificOutput", {})} \
        if more or "hookSpecificOutput" in other else None
    return json.dumps({**other, **({"hookSpecificOutput": spec} if spec else {})})


def entry(argv, moving=lambda: False):
    """The ouroboros-task entry's fast path: `ouro-hook …` or `_ouro-wrap -- …`. While the data is being moved
    (layout.moving), a hook adds nothing; a wrap only puts the hooks on the words, so it never waits."""
    verb, rest = (argv[0], argv[1:]) if argv else ("", [])
    if verb == "_ouro-wrap":
        return cmd_wrap(rest)
    return 0 if moving() else main(rest)


def main(argv):
    """`ouroboros-task ouro-hook <event> [--harness claude|codex]`: always exits 0, so a hook never fails a session."""
    event = argv[0] if argv else ""
    harness = argv[argv.index("--harness") + 1] if "--harness" in argv[:-1] else "claude"
    try:
        data = json.loads(sys.stdin.read() or "{}")
        data = data if isinstance(data, dict) else {}
        data["no_cut"] = "--no-cut" in argv   # only ever turns the cut off
        out = answer(event, data, harness)
    except Exception:
        out = ""
    if out:
        sys.stdout.write(out + "\n")
    return 0
