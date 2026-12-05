"""Context rules and a session's context state (docs/ouroboros.md "Context, just in time"), for ouro's hooks.

A rule is a short file: frontmatter `id` (else its file's name), `paths:` (globs from the agent's repo root; one
without a `/` matches a name anywhere), `commands:` (a command's first words), `when:` (a message's words, or a tag
like `<ouroboros-github>`), `errors:` (words in a failed tool's output: the rule is a remedy, given only after such
a failure, its `commands:` if any narrowing which) and `replies:` (a REPLIES check a Guide's own reply meets at Stop:
given at its next prompt), then the words to give. Rules come
from fixed layers in one order, LAYERS: when two layers give one id, the first one's words go in and the text names
the other (never one picked silently); under the cap the last layers are left out first. A rule fires once a session
(again after compaction). Agent-workflow files an agent changes are flagged for its task's review, never reverted.
The context log keeps ids and numbers only, whether or not personal analytics is on, for the Gardener.
"""

import fcntl
import hashlib
import json
import os
import re
import shlex
import subprocess
import time

from . import base, sidecars
from .shipped_archetypes import RULES as SHIPPED

# The precedence, first to last (docs/ouroboros.md names it; a test keeps the two equal). sidecar: sidecars.py; stream:
# no source until streams are built (Build units 4.2).
LAYERS = ("user", "sidecar", "repo", "stream", "space", "archetype", "shipped")
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch")
# Files that steer agents by name: their instructions, settings and hooks, and git's hooks. Any case: macOS's disk
# ignores it, so claude.md is the CLAUDE.md a CLI loads. HOME_WORKFLOW and own() add the folders outside a repo.
WORKFLOW = re.compile(r"(?:^|/)(?:\.claude|\.codex|\.githooks|\.husky|\.git/hooks)/|(?:^|/)(?:CLAUDE(?:\.local)?|AGENTS)\.md$", re.I)
HOME_WORKFLOW = (".claude/CLAUDE.md", ".claude/settings.json", ".claude/rules", ".claude/agents", ".claude/commands",
                 ".claude/skills", ".claude/hooks", ".claude/output-styles", ".claude/settings.local.json",
                 ".codex/AGENTS.md", ".codex/config.toml", ".codex/hooks.json", ".codex/rules", ".codex/prompts",
                 ".codex/skills", ".agents/skills")
# ~/.claude.json is left out: Claude Code rewrites it on its own all through a session. machine() leaves out the rest
# the tools write themselves, each only where that tool writes it.
LOST = "agent-workflow folders outside the repo (the record of them at the session's start was lost)"
SEEN_CAP = 3000     # files and folders one own() folder may hold before the sweep says it can't check it
KNOWN = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")   # a repo's own, which another name can be a hard link to
STATUS = re.compile(r"Status: (done|partial|blocked|needs-input) after (\d+) pass(?:es)?: \S")
LOG_FIELDS = {"hook", "rule", "layer", "session", "task", "space", "kind", "agent", "n", "state", "passes", "archetype", "lean"}
WORD = re.compile(r"^[A-Za-z0-9_.:@/\[\]-]{1,80}$")
SESSION_DAYS = 30
# git reads that write nothing under .git and run no fsmonitor (core/worktree.js's READ): a hook runs every turn
READ = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "diff.autoRefreshIndex=false")


# ---- rules -------------------------------------------------------------------------------------------------------

def root():
    """The person's rules: OUROBOROS_TASK_RULES, else <config>/ouroboros/rules beside their archetypes."""
    if os.environ.get("OUROBOROS_TASK_RULES"):
        return os.environ["OUROBOROS_TASK_RULES"]
    x = os.environ.get("XDG_CONFIG_HOME", "")
    return os.path.join(x if x.startswith("/") else os.path.join(base.HOME, ".config"), "ouroboros", "rules")


def _list(v):
    """A frontmatter value as a list of words: a list, a flow list of bare words (`[a, b]`), or one word."""
    if isinstance(v, str) and v.startswith("[") and v.endswith("]"):
        v = [x.strip().strip("\"'") for x in v[1:-1].split(",")]
    return [v] if isinstance(v, str) and v else [x for x in v if isinstance(x, str) and x] if isinstance(v, list) else []


def parse(text):
    """(frontmatter, body): archetypes.parse's `key: value` lines, and a YAML list under a key (Claude Code's
    .claude/rules shape: `paths:`, then `  - "src/**"` lines)."""
    from . import archetypes, templates
    meta, body = archetypes.parse(text)
    m, key, built = templates.FRONT.match(text), None, set()
    for line in m.group(0).splitlines()[1:-1] if m else []:
        item = re.match(r"\s*-\s+(.*)", line)
        if item and key and (key in built or meta.get(key) == ""):
            meta[key] = (meta[key] if key in built else []) + [archetypes._value(item.group(1))]
            built.add(key)
        elif not item and not line[:1].isspace() and ":" in line:
            key = line.partition(":")[0].strip()
    return meta, body


def rule(text, layer, path=None, name=None):
    """{id, layer, paths, commands, when, body, path}, or None for one with no words."""
    meta, body = parse(text)
    rid = str(meta.get("id") or name or "")
    if not body or not rid:
        return None
    return {"id": rid, "layer": layer, "paths": _list(meta.get("paths")), "commands": _list(meta.get("commands")),
            "when": _list(meta.get("when")), "errors": _list(meta.get("errors")), "replies": _list(meta.get("replies")),
            "body": body, "path": path}


def _folder(d, layer, need=None):
    out = []
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    for f in names:
        if f.endswith(".md") and not f.startswith("."):
            p = os.path.join(d, f)
            try:
                with open(p, encoding="utf-8") as fh:
                    r = rule(fh.read(), layer, p, f[:-3])
            except (OSError, UnicodeDecodeError):
                continue
            if r and (need is None or r[need]):
                out.append(r)
    return out


def archetype_rules(name):
    """The rules an archetype's chain names in `rules:` (its own level's first), each found by name in the person's
    archetypes/rules over the shipped ones."""
    from . import archetypes
    try:
        levels = archetypes.chain(name) if name else []
    except archetypes.Fail:
        return []
    want = []
    for lv in reversed(levels):
        want += [n for n in _list(lv["meta"].get("rules")) if n not in want and archetypes.NAME.fullmatch(n)]
    out = []
    for n in want:
        p = os.path.join(archetypes.own_dir(), "rules", n + ".md")
        try:
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            text, p = SHIPPED.get(n), None
        r = rule(text, "archetype", p, n) if text else None
        if r:
            out.append(r)
    return out


def sources(w, top, harness):
    """{layer: [rule]} for an agent (w: ouro.who's space and archetype; top: its repo's root, or its folder)."""
    out = {layer: [] for layer in LAYERS}
    out["user"] = _folder(root(), "user")
    out["sidecar"] = sidecars.rules(top)
    if harness != "claude" and top:   # Claude Code reads a repo's path-scoped .claude/rules itself
        # a repo's rules steer by path only, as Claude Code's do: a cloned repo never answers a command or a message
        out["repo"] = [{**r, "commands": [], "when": [], "errors": [], "replies": []} for r in _folder(os.path.join(top, ".claude", "rules"), "repo", need="paths")]
    space = w.get("space") or ""
    if re.fullmatch(r"[\w.-]+", space):
        out["space"] = _folder(os.path.join(root(), "spaces", space), "space")
    out["archetype"] = archetype_rules(w.get("archetype"))
    out["shipped"] = [r for r in (rule(t, "shipped", None, n) for n, t in sorted(SHIPPED.items())) if r]
    return out


def resolve(found, fires):
    """[(rule, others)] in layer order, one per id among the rules that fire: the first layer's, with any later one
    whose words differ. Matched first, so a rule that doesn't fire here never silences one that does."""
    first, order = {}, []
    for layer in LAYERS:
        for r in filter(fires, found.get(layer, [])):
            if r["id"] not in first:
                first[r["id"]] = (r, [])
                order.append(r["id"])
            elif r["body"] != first[r["id"]][0]["body"]:
                first[r["id"]][1].append(r)
    return [first[i] for i in order]


def _glob(p):
    """A glob as a regex: `**/` any folders (none too), `*` and `?` within one name, `{a,b}` either."""
    out, i = "", 0
    while i < len(p):
        if p.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif p.startswith("**", i):
            out, i = out + ".*", i + 2
        elif p[i] == "{" and "}" in p[i:]:
            j = p.index("}", i)
            out, i = out + "(?:" + "|".join(re.escape(x) for x in p[i + 1:j].split(",")) + ")", j + 1
        else:
            out, i = out + {"*": "[^/]*", "?": "[^/]"}.get(p[i], re.escape(p[i])), i + 1
    return re.compile(out + r"\Z")


def _path_ok(pattern, rel):
    pattern = pattern[2:] if pattern.startswith("./") else pattern
    return bool(_glob(pattern).match(rel if "/" in pattern else os.path.basename(rel)))


WRAPPERS = {"env", "command", "sudo", "time", "nohup", "exec", "builtin"}


def segments(command):
    """Each simple command's words: split at operators and newlines, its leading VAR=value words, wrappers (env,
    sudo, …) and their options left out."""
    from .ouro import _OPS, _shell_words
    try:
        tokens = _shell_words(command, True)
    except ValueError:
        tokens = command.split()
    seg, wrapped = [], False
    for t in tokens + [";"]:
        if t and set(t) <= set(_OPS):
            if seg:
                yield seg
            seg, wrapped = [], False
        elif seg:
            seg.append(t)
        elif t in WRAPPERS or wrapped and t.startswith("-"):
            wrapped = True   # an option of a wrapper's (sudo -E): its value, if any, would read as the command
        elif not re.match(r"[A-Za-z_]\w*=", t):
            seg.append(t)


def touched(tool, tool_input):
    """(paths, command) a tool call is about: a file tool's path, the files of a Codex patch, a shell command."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool in ("Read", "Edit", "Write", "MultiEdit"):
        return [ti.get("file_path")], None
    if tool == "NotebookEdit":
        return [ti.get("notebook_path")], None
    cmd = ti.get("command")
    cmd = shlex.join(map(str, cmd)) if isinstance(cmd, list) else cmd if isinstance(cmd, str) else ""
    if tool == "apply_patch":   # ASSUMED: Codex documents only that it is tool_input.command; this is its patch format
        return re.findall(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", cmd, re.M), None
    if tool == "Bash":
        return [], cmd
    return [], None


def top(cwd):
    """The repo root of cwd, else cwd itself (real paths)."""
    got = _git(cwd, "rev-parse", "--show-toplevel") if cwd else None
    return os.path.realpath(got.strip() if got and got.strip() else cwd) if cwd else None


def _rel(paths, cwd, root_):
    out = []
    for p in paths:
        if isinstance(p, str) and p and root_:
            a = os.path.realpath(os.path.join(cwd or root_, os.path.expanduser(p)))
            r = os.path.relpath(a, root_)
            out.append(a if r.startswith("..") else r)
    return out


def matching(found, paths, command, cwd, root_):
    """[(rule, others)] whose paths: match a path (a file tool's, or one a command names) or whose commands: begin a
    simple command, in layer order."""
    segs = list(segments(command)) if command else []
    here = _where(paths, command, cwd)
    there = _there(here) if here and root_ and os.path.isdir(sidecars.root()) else root_
    if there != root_:   # the session's folder isn't where this acts
        found = {**found, "sidecar": sidecars.rules(there)}
    named = [w for s in segs for w in s[1:] if not w.startswith("-") and ("/" in w or "." in w)]
    rels = [r for r in _rel(list(paths) + named, cwd, root_) if not os.path.isabs(r)]
    return resolve(found, lambda r: not r["errors"] and (any(_path_ok(p, rel) for p in r["paths"] for rel in rels) or
                   any(calls(s, c) for c in r["commands"] for s in segs)))


def remedies(found, command, output):
    """[(rule, others)] whose errors: words stand in a failed tool's output, any case (and whose commands:, if any,
    begin one of the command's simple commands), in layer order."""
    text, segs = str(output or "").lower(), list(segments(command)) if command else []
    return resolve(found, lambda r: any(e.lower() in text for e in r["errors"]) and
                   (not r["commands"] or any(calls(s, c) for c in r["commands"] for s in segs)))


def calls(seg, command):
    """A simple command's words begin with command's; a program named bare matches one run by its full path too
    (briefs write `/…/bin/ouroboros-task ready`)."""
    c = command.split()
    if not c or not seg:
        return False
    seg = [seg[0] if "/" in c[0] else os.path.basename(seg[0])] + seg[1:]
    if seg[0] == "git":
        seg = seg[:1] + _git_args(seg[1:])[1]
    return len(seg) >= len(c) and seg[:len(c)] == c


GIT_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}


def _git_args(words):
    """(the folder git's -C options name, or None; its words after its own options): `git -C a -c k=v commit`."""
    i, where = 0, None
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            where = os.path.join(where or "", words[i + 1])
        i += 2 if words[i] in GIT_VALUED else 1
    return where, words[i:]


def _there(here):
    """The repo root a tool call acts in, from here's nearest folder that exists (that folder, outside any repo)."""
    h = os.path.realpath(here)
    while not os.path.isdir(h) and os.path.dirname(h) != h:
        h = os.path.dirname(h)
    got = (_git(h, "rev-parse", "--show-toplevel") or "").strip()
    return os.path.realpath(got) if got else h


def _where(paths, command, cwd):
    """The folder a tool call acts in: the last `cd <dir>` or `git -C <dir>` of a command, a file tool's folder, else
    cwd."""
    here = None
    for s in segments(command) if command else []:
        if s[0] == "cd" and len(s) > 1:
            here = os.path.join(here or cwd or "", os.path.expanduser(s[1]))
        elif os.path.basename(s[0]) == "git" and _git_args(s[1:])[0]:
            here = os.path.join(here or cwd or "", os.path.expanduser(_git_args(s[1:])[0]))
    p = next((x for x in paths if isinstance(x, str) and x), None)
    if here is None and p:
        here = os.path.dirname(os.path.join(cwd or "", os.path.expanduser(p)))
    return here or cwd


def asked(found, message):
    """[(rule, others)] whose when: words stand in the message as whole words, any case, in layer order."""
    return resolve(found, lambda r: asks(r, message))


def asks(r, message):
    text = str(message or "").lower()
    return not r["errors"] and any(re.search(_when(w), text) for w in r["when"])


# A reference a reply gives in no GitHub autolink form (OURO-91: references are short, never URLs): a GitHub URL, a
# bare #12 with no repo before it, a short sha with no repo@ (alone in backticks too). Fenced code is set aside.
_FENCE = re.compile(r"```.*?(?:```|$)", re.S)
_GH_URL = re.compile(r"https?://github\.com/[\w.-]+/[\w.-]+/(?:pull|issues|commit)/\w")
_SHA = r"(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}"
_ASIDE = re.compile(r"`(" + _SHA + r")`|`[^`\n]*`|\[[^\]\n]{0,300}\]\([^)\s]{0,2000}\)|(?<![\w.+-])(?:https?|task|space|file):[^\s)]+")
_BARE = re.compile(r"(?<![\w/.#@-])#\d{2,}\b|(?<![\w/.@-])\b" + _SHA + r"\b")


def bare_reference(text):
    """Whether a reply gives a reference in no GitHub autolink form."""
    t = _FENCE.sub(" ", str(text or ""))
    return bool(_GH_URL.search(t) or _BARE.search(_ASIDE.sub(lambda m: f" {m.group(1) or ''} ", t)))


REPLIES = {"bare-reference": bare_reference}


def replied(found, message):
    """[(rule, others)] whose replies: checks the agent's own reply meets, in layer order."""
    return resolve(found, lambda r: any(REPLIES.get(x, lambda _: False)(message) for x in r["replies"]))


def _when(w):
    """A when: word as a regex: a tag (`<ouroboros-github>`) matches it opened with attributes too."""
    tag = re.fullmatch(r"<([\w-]+)>", w)
    return "<" + re.escape(tag.group(1).lower()) + r"(?=[\s/>])" if tag else r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)"


def words(r, others):
    """A rule as given: its words, and any other layer's differing rule of that id named with where it is."""
    text = f'Rule "{r["id"]}" ({r["layer"]}): {r["body"]}'
    for o in others:
        text += (f' It differs from rule "{o["id"]}" in the {o["layer"]} layer ({o["path"] or "shipped with Ouroboros"}):'
                 f' this one, the {r["layer"]} layer\'s, comes first. If the difference matters here, say so in your report.')
    return text


# ---- a session's and a task's state ------------------------------------------------------------------------------

def _state(*parts):
    return os.path.join(base.WHERE.roots["state"], "context", *parts)


def _key(s):
    return hashlib.sha256(str(s).encode()).hexdigest()[:24]


class _Locked:
    """A small JSON file read and written under its lock; {} with no path (nothing kept)."""

    def __init__(self, path):
        self.path, self.data, self.f = path, {}, None

    def __enter__(self):
        if not self.path:
            return self.data
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        self.f = open(self.path + ".lock", "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        try:
            with open(self.path) as fh:
                got = json.load(fh)
            self.data.update(got if isinstance(got, dict) else {})
        except (OSError, ValueError):
            pass
        return self.data

    def __exit__(self, kind, *_):
        if not self.f:
            return
        try:
            if kind is None:
                tmp = f"{self.path}.{os.getpid()}.tmp"
                with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
                    json.dump(self.data, fh)
                os.replace(tmp, self.path)
        finally:
            fcntl.flock(self.f, fcntl.LOCK_UN)
            self.f.close()


def session(sid):
    """One agent session's state: who it is, its repo root, its start (workers), rules fired, notes to give."""
    return _Locked(_state("sessions", _key(sid) + ".json") if sid else None)


def task(key):
    """One task's flags, which its helpers read: agent-workflow files its work changed."""
    return _Locked(_state("tasks", _key(key) + ".json") if key else None)


def prune():
    """Sessions untouched for SESSION_DAYS go."""
    d, cut = _state("sessions"), time.time() - SESSION_DAYS * 86400
    try:
        for e in os.scandir(d):
            if e.stat().st_mtime < cut:
                os.remove(e.path)
    except OSError:
        pass


# ---- the report contract and agent-workflow files ----------------------------------------------------------------

def status(message):
    """(state, passes) from a final message's last line, `<hc …/>` lines after it skipped; (None, None) without one."""
    lines = [x.strip().strip("*`_").strip() for x in str(message or "").splitlines()]
    lines = [x for x in lines if x and not re.fullmatch(r"<hc\b[^>]*/>", x)]
    m = STATUS.match(lines[-1]) if lines else None
    return (m.group(1), int(m.group(2))) if m else (None, None)


def _git(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd, *READ, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _hooks(cwd):
    """What git's hooks are now: the hooks folder's files (not the samples) and core.hooksPath."""
    d = (_git(cwd, "rev-parse", "--git-path", "hooks") or "").strip()
    d = os.path.join(cwd, d) if d and not os.path.isabs(d) else d
    seen = []
    try:
        for e in sorted(os.scandir(d), key=lambda e: e.name) if d else []:
            if not e.name.endswith(".sample"):
                s = e.stat()
                seen.append([e.name, s.st_size, s.st_mtime_ns])
    except OSError:
        pass
    return [seen, (_git(cwd, "config", "--get", "core.hooksPath") or "").strip()]


def own():
    """The folders outside any repo that steer agents: Ouroboros's rules, sidecars and archetypes, and the files and folders
    the CLIs read from the home (not their transcripts or caches)."""
    from . import archetypes
    return [root(), sidecars.root(), archetypes.own_dir()] + [os.path.join(base.HOME, p) for p in HOME_WORKFLOW]


def _under(full, folders):
    return any(full == d or full.startswith(d.rstrip("/") + "/") for d in map(os.path.realpath, folders))


def is_workflow(p, root_):
    """An agent-workflow file by its name, in any case, a hard link to one of the repo's own instruction files, or a
    file in own()."""
    full = p if os.path.isabs(p) else os.path.join(root_ or "", p)
    if WORKFLOW.search(p) or _under(os.path.realpath(full), own()):
        return True
    try:
        st = os.stat(full)
    except OSError:
        return False
    for k in KNOWN:
        try:
            other = os.stat(os.path.join(root_ or "", k))
        except OSError:
            continue
        if (st.st_dev, st.st_ino) == (other.st_dev, other.st_ino):
            return True
    return False


def _changed(t, head):
    """Paths changed since head: committed, changed in the tree, or new and not ignored. A rename is its two names (a
    workflow file moved away is a change to it). Without an index refresh a touched file reads as changed: _same
    weeds those out."""
    return set((_git(t, "diff", "--name-only", "--no-renames", head) or "").splitlines()) | \
        set((_git(t, "ls-files", "--others", "--exclude-standard") or "").splitlines())


def _same(t, head, p):
    """The file is what head holds: its mode and its blob (a link's target, not what it points to), hashed here as it
    lies (no filter runs: one can run any program)."""
    got = (_git(t, "ls-tree", head, "--", p) or "").split()
    if len(got) < 3:
        return False
    full = os.path.join(t, p)
    try:
        st = os.lstat(full)
        if os.path.islink(full):
            data, mode = os.readlink(full).encode(), "120000"
        else:
            with open(full, "rb") as fh:
                data = fh.read()
            mode = "100755" if st.st_mode & 0o100 else "100644"
    except OSError:
        return False
    h = (hashlib.sha256 if len(got[2]) == 64 else hashlib.sha1)(b"blob %d\0" % len(data) + data).hexdigest()
    return (got[0], got[2]) == (mode, h)


def machine():
    """(folder, pattern) pairs of what the tools write themselves: Claude Code's skill sync, the service's archetype
    sync (service/sync.ts: its tombstones and temporary files)."""
    from . import archetypes
    return [(os.path.realpath(os.path.join(base.HOME, ".claude", "skills", "synced")), re.compile(r"/")),
            (os.path.realpath(archetypes.own_dir()), re.compile(r"^/\.deleted/|\.host-tmp$"))]


def _machine(p, skip):
    return any(p.startswith(d + "/") and pat.search(p[len(d):]) for d, pat in skip)


def _seen(folders, was=None):
    """{real path: [size, mtime, sha256]} of every file in the folders but machine()'s, to tell at Stop what changed
    there by its words (a file whose size and mtime are was's keeps was's digest unread). Each folder is walked once
    (a link back up is not walked again); one with more than SEEN_CAP entries is "<folder> (too big to check)"."""
    was, out, skip = was or {}, {}, machine()

    def note(p):
        try:
            st = os.stat(p)
            old = was.get(p)
            if isinstance(old, list) and old[:2] == [st.st_size, st.st_mtime_ns]:
                out[p] = old
                return
            with open(p, "rb") as fh:
                out[p] = [st.st_size, st.st_mtime_ns, hashlib.sha256(fh.read()).hexdigest()]
        except OSError:
            pass

    for d in map(os.path.realpath, folders):
        if os.path.isfile(d):
            note(d)
            continue
        visited, n = set(), 0
        for dirpath, dirs, files in os.walk(d, followlinks=True):   # skills are often links
            try:
                st = os.stat(dirpath)
            except OSError:
                dirs[:] = []
                continue
            if (st.st_dev, st.st_ino) in visited:
                dirs[:] = []
                continue
            visited.add((st.st_dev, st.st_ino))
            n += 1 + len(files)
            if n > SEEN_CAP:
                out[d + " (too big to check)"] = "cap"
                break
            for f in files:
                p = os.path.join(dirpath, f)
                if not _machine(p, skip):
                    note(p)
    return out


def _digest(t, p):
    try:
        with open(os.path.join(t, p), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def git_start(cwd):
    """Where a session starts: its repo, HEAD, git's hooks, and the agent-workflow files already changed then, by
    content (another agent's, not this one's, unless they change again)."""
    t = top(cwd)
    head = (_git(t, "rev-parse", "HEAD") or "").strip() if t else ""
    if not head:
        return {}
    return {"top": t, "head": head, "hooks": _hooks(t),
            "dirty": {p: _digest(t, p) for p in _changed(t, head) if is_workflow(p, t)}}


def _own_file(sid):
    return _state("sessions", _key(sid) + ".own.json")


def own_start(sid):
    """own() as a session found it, kept beside its state (hundreds of files: not read on every tool call)."""
    with _Locked(_own_file(sid) if sid else None) as seen:
        if "files" not in seen:
            seen["files"] = _seen(own())


def swept(start, sid):
    """Agent-workflow files changed since the session's start (committed, changed, new, in own()) and "git hooks"."""
    with _Locked(_own_file(sid) if sid else None) as seen:   # written back: its mtime keeps prune() off it
        was = seen.get("files")
    if was is None:
        mine = [LOST]
    else:
        now = _seen(own(), was)
        words = lambda v: v[2:] if isinstance(v, list) else v   # noqa: E731  (a touch alone is no change)
        mine = sorted(p for p in set(now) | set(was) if words(now.get(p)) != words(was.get(p)) or now[p] == "cap")
    t, dirty = start.get("top"), start.get("dirty") or {}
    if not t:
        return mine
    hits = sorted(p for p in _changed(t, start["head"]) if is_workflow(p, t)
                  and (_digest(t, p) != dirty[p] if p in dirty else not _same(t, start["head"], p)))
    return mine + hits + (["git hooks"] if _hooks(t) != start.get("hooks") else [])


def workflow(paths, cwd, root_):
    return [p for p in _rel(paths, cwd, root_) if is_workflow(p, root_)]


# ---- the context log ---------------------------------------------------------------------------------------------

def log(e, **fields):
    """One line in <data>/context-log/YYYY-MM.jsonl: ids and numbers only. Never raises."""
    try:
        row = {"t": int(time.time() * 1000), "e": e}
        for k, v in fields.items():
            if k in LOG_FIELDS and (isinstance(v, (bool, int)) or isinstance(v, str) and WORD.match(v)):
                row[k] = v
        d = os.path.join(base.WHERE.roots["data"], "context-log")
        os.makedirs(d, mode=0o700, exist_ok=True)
        fd = os.open(os.path.join(d, time.strftime("%Y-%m") + ".jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, (json.dumps(row, separators=(",", ":")) + "\n").encode())
        finally:
            os.close(fd)
    except Exception:
        pass
