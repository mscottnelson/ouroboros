"""Sidecars (docs/ouroboros.md "Sidecars: personal and work"): context overlays bound by scope.

Each is a folder under root(), named for it: `sidecar.json` and `rules/` (the rules' `sidecar` layer). sidecar.json:
  {"scope": {"paths": ["~/work/**"], "owners": ["acme"]},
   "identity": {"name": "Ada L", "email": "ada@acme.example", "gh": "ada-acme"}, "local": true}
A folder is in the first sidecar, by name, whose scope holds it: a path glob it, a parent or its repo's main checkout
matches, or a git remote's owner (any case; `host/owner` pins
its host). In none, it is in the one with no scope (personal, the rest). Only that
one's rules, identity and memory (graph scope `sidecar:<name>`) reach the session: never another sidecar's.
"""

import json
import os
import re

from . import base


def root():
    """OUROBOROS_TASK_SIDECARS, else <config>/sidecars (layout.py)."""
    return os.environ.get("OUROBOROS_TASK_SIDECARS") or base.WHERE.sidecars()


def _all():
    """([(name, conf)] by name, [names that can't be read]): a sidecar.json that doesn't parse, or whose scope is there
    but not lists of words, is broken, and a broken one stops every sidecar (never a silent fall back to another)."""
    out, broken = [], []
    try:
        names = sorted(n for n in os.listdir(root()) if not n.startswith("."))
    except OSError:
        return out, broken
    for n in names:
        p = os.path.join(root(), n, "sidecar.json")
        if not os.path.isdir(os.path.dirname(p)):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                conf = json.load(f)
        except (OSError, ValueError):
            conf = None
        s = conf.get("scope", {}) if isinstance(conf, dict) else None
        ok = isinstance(s, dict) and all(isinstance(s.get(k, []), list) and all(isinstance(x, str) and x for x in s.get(k, []))
                                         for k in ("paths", "owners"))
        (out if ok else broken).append((n, conf) if ok else n)
    return out, broken


def _scope(conf):
    s = conf.get("scope") or {}
    return s.get("paths") or [], s.get("owners") or []


def owners(top):
    """The owners of a repo's remotes (its own config only), each bare and with its host: `acme` and
    `github.com/acme` of git@github.com:acme/app.git or https://github.com/acme/app."""
    from .rules import _git
    got = _git(top, "config", "--local", "--get-regexp", r"^remote\..*\.url$") if top else None
    out = set()
    for line in (got or "").splitlines():
        url = line.partition(" ")[2].strip()
        m = re.match(r"[a-z][\w+.-]*://(?:[^@/]*@)?([^/:]+)(?::\d+)?/([^/]+)/", url) or \
            re.match(r"(?:[^@/:]*@)?([^/:]+):([^/]+)/", url)
        if m:
            out |= {m.group(2).lower(), f"{m.group(1)}/{m.group(2)}".lower()}
    return out


def _main(top):
    """The main checkout of the worktree at top, only when that repo lists top as its worktree back (a `.git` file
    alone can name any repo)."""
    from .rules import _git
    common = os.path.realpath((_git(top, "rev-parse", "--path-format=absolute", "--git-common-dir") or "").strip() or top)
    listed = _git(common, "worktree", "list", "--porcelain") or ""
    trees = [os.path.realpath(x[9:]) for x in listed.splitlines() if x.startswith("worktree ")]
    real = os.path.realpath(top)
    return trees[0] if real in trees[1:] else None


def _folders(top):
    """top, its real path and its parents, and its repo's main checkout's (a worktree may lie anywhere)."""
    from .rules import _git
    tops = {top, os.path.realpath(top)}
    main = _main(top)
    if main:
        tops.add(main)
    out = set()
    for t in tops:
        while t and t not in out:
            out.add(t)
            t = os.path.dirname(t)
    return out


def of(top):
    """(name, conf, problem) of the sidecar a folder is in: (None, {}, None) for none, (None, {}, words) when the
    sidecars can't say (one broken, or more than one with no scope)."""
    from .rules import _glob
    cars, broken = _all()
    if broken:
        return None, {}, f"the sidecar {', '.join(broken)} can't be read (its sidecar.json or its scope)"
    if not top or not cars:
        return None, {}, None
    folders, owned = None, None
    for name, conf in cars:
        paths, own = _scope(conf)
        if paths:
            folders = folders if folders is not None else _folders(top)
            pats = {q for p in map(os.path.expanduser, paths) for q in (p, os.path.realpath(p))}
            pats |= {p[:-3] for p in pats if p.endswith("/**")}   # ~/work/** holds ~/work itself
            if any(_glob(p).match(f) for p in pats for f in folders):
                return name, conf, None
        if own:
            owned = owned if owned is not None else owners(top)
            if owned & {o.lower() for o in own}:
                return name, conf, None
    rest = [(n, c) for n, c in cars if not any(_scope(c))]
    if len(rest) > 1:
        return None, {}, f"the sidecars {', '.join(n for n, _ in rest)} all have no scope, so none is the rest"
    return (*rest[0], None) if rest else (None, {}, None)


def memory_scope(top):
    """The graph scope of a folder's sidecar memory (3.6), None in none or when the sidecars can't say: a session
    reads only its own sidecar's, never another's."""
    name = of(top)[0]
    return f"sidecar:{name}" if name else None


COMMANDS = ["git commit", "git tag", "gh"]


def identity(name, conf):
    """The identity rule: who to commit and use gh as, given at the first commit, tag or gh command."""
    i = conf.get("identity") if isinstance(conf.get("identity"), dict) else {}
    s = lambda k: str(i.get(k) or "").strip()   # noqa: E731
    who = f"{s('name')} <{s('email')}>" if s("name") and s("email") else s("email")
    parts = ([f"commit as {who} (check `git config user.email`)"] if who else []) + \
            ([f"use the gh account {s('gh')} (`gh auth status`)"] if s("gh") else [])
    if not parts:
        return None
    return {"id": name + "-identity", "layer": "sidecar", "paths": [], "commands": COMMANDS,
            "when": [], "errors": [], "path": os.path.join(root(), name, "sidecar.json"),
            "body": f"This folder is in the {name} sidecar: " + "; ".join(parts) + "."}


def rules(top):
    """The sidecar layer for a folder: its sidecar's rules, then its identity rule; when the sidecars can't say, only
    a rule saying so (no sidecar's rules or identity at all)."""
    from .rules import _folder
    name, conf, problem = of(top)
    if problem:
        return [{"id": "sidecar-problem", "layer": "sidecar", "paths": ["*"], "commands": COMMANDS, "when": [],
                 "errors": [], "path": root(), "body": f"No sidecar's rules or identity apply: {problem}. Ask the "
                 "person which git and gh identity to use here before you commit, tag or use gh."}]
    if not name:
        return []
    ident = identity(name, conf)
    return _folder(os.path.join(root(), name, "rules"), "sidecar") + ([ident] if ident else [])
