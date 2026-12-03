"""Archetypes: the personas a task's agent or a Guide starts as, composed from the most generic up.

An archetype is a Markdown file: frontmatter (name, extends, kind, scope, pick-when, status, and optional pairs,
agent, model, effort) and a body that says only what its level adds. Composing walks `extends` up to a root: the
root's body first, then each child's; settings merge with the child's winning, and `kind` is inherited. The bases
are the role instructions (templates.instructions), so Settings' editors still edit them: `guide` (assistant.md),
`worker` and `reviewer`. Shipped archetypes are the repo's archetypes/ folder, carried inside shepherdr-task as
shipped_archetypes.py so they reach every machine it goes to; the person's own, in ~/.config/ouroboros/archetypes/,
override a shipped one by name. A version is a short hash of the composed text.
"""

import hashlib
import json
import os
import re

from .base import Fail, HOME
from . import templates
from .shipped_archetypes import ARCHETYPES as SHIPPED

BASES = {"guide": ("assistant", "guide"), "worker": ("worker", "worker"), "reviewer": ("reviewer", "helper")}
KINDS = ("guide", "worker", "helper")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
# Not settings: each level's own
OWN_KEYS = ("name", "extends", "status")


def own_dir():
    """The person's archetypes: $XDG_CONFIG_HOME's when set (absolute), else ~/.config's, as herdr-core's templates."""
    if os.environ.get("SHEPHERDR_TASK_ARCHETYPES"):
        return os.environ["SHEPHERDR_TASK_ARCHETYPES"]
    x = os.environ.get("XDG_CONFIG_HOME", "")
    return os.path.join(x if x.startswith("/") else os.path.join(HOME, ".config"), "ouroboros", "archetypes")


def _value(v):
    """A frontmatter value: a flow list or map (`{ paths: ["db/**"] }`), a quoted string, or the words as they are."""
    v = v.strip()
    if v[:1] in "[{":
        try:
            return json.loads(re.sub(r'([{,]\s*)([A-Za-z_][\w-]*)\s*:', r'\1"\2":', v))
        except ValueError:
            return v
    return v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v


def parse(text):
    """(frontmatter as a dict, body). Top-level `key: value` lines; a ` #` starts a comment outside quotes."""
    m = templates.FRONT.match(text)
    if not m:
        return {}, text.strip()
    meta = {}
    for line in m.group(0).splitlines()[1:-1]:
        line = re.sub(r"\s+#(?=(?:[^\"']*[\"'][^\"']*[\"'])*[^\"']*$).*", "", line)
        k, sep, v = line.partition(":")
        if sep and k.strip() and not k.startswith((" ", "\t")):
            meta[k.strip()] = _value(v)
    return meta, text[m.end():].strip()


def files():
    """Every archetype file by name: the shipped ones, then the person's own over them. -> {name: (text, origin, path)}"""
    out = {name: (text, "shipped", None) for name, text in SHIPPED.items()}
    d = own_dir()
    try:
        names = sorted(os.listdir(d))
    except OSError:
        names = []
    for f in names:
        if f.endswith(".md") and NAME.fullmatch(f[:-3]):
            try:
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    out[f[:-3]] = (fh.read(), "yours", os.path.join(d, f))
            except (OSError, UnicodeDecodeError):
                continue
    for base in BASES:   # a base is its role file, which Settings edits
        out.pop(base, None)
    return out


def chain(name, found=None):
    """The levels from the root up to `name`, each {name, meta, body, origin}; a base's body is None until compose()
    reads it. Raises Fail on an unknown name, a cycle, a missing parent or a kind that changes along the way."""
    found = files() if found is None else found
    if name not in BASES and name not in found:
        raise Fail(f'No archetype "{name}". `shepherdr-task archetypes` lists them.')
    levels, seen = [], []
    while name:
        if name in seen:
            raise Fail(f"{name} extends itself: {' > '.join(seen[seen.index(name):] + [name])}.")
        seen.append(name)
        if name in BASES:
            levels.append({"name": name, "meta": {"name": name, "kind": BASES[name][1], "status": "active"}, "body": None,
                           "origin": "base"})
            break
        meta, body = parse(found[name][0])
        if meta.get("name") not in (None, name):
            raise Fail(f"{name}.md says its name is {meta['name']}.")
        levels.append({"name": name, "meta": meta, "body": body, "origin": found[name][1]})
        parent = meta.get("extends") or None
        if parent and parent not in BASES and parent not in found:
            raise Fail(f"{name} extends {parent}, which isn't an archetype.")
        name = parent
    levels.reverse()
    kind = None
    for i, lv in enumerate(levels):
        k = lv["meta"].get("kind") or kind
        if not k:
            raise Fail(f"{lv['name']} has no parent, so it needs a kind (guide, worker or helper).")
        if k not in KINDS:
            raise Fail(f"{lv['name']}'s kind is {k}: it's guide, worker or helper.")
        if kind and k != kind:
            raise Fail(f"{lv['name']} is kind {k}, but {levels[i - 1]['name']} is kind {kind}.")
        kind = k
    return levels


def settings(levels):
    """The chain's settings, the child's winning; `kind` among them."""
    out = {}
    for lv in levels:
        out.update({k: v for k, v in lv["meta"].items() if k not in OWN_KEYS and v not in ("", None)})
    return out


def compose(name):
    """{name, kind, chain, status, origin, settings, text, version}: the archetype as an agent starts from it."""
    levels = chain(name)
    for lv in levels:
        if lv["body"] is None:
            lv["body"] = templates.instructions(BASES[lv["name"]][0])
    text = "\n\n".join(lv["body"] for lv in levels if lv["body"])
    top, conf = levels[-1], settings(levels)
    return {"name": name, "kind": conf["kind"], "chain": [lv["name"] for lv in levels],
            "status": top["meta"].get("status") or "draft", "origin": top["origin"], "settings": conf, "text": text,
            "version": hashlib.sha256(text.encode()).hexdigest()[:8]}


def defaults(name):
    """A task archetype's agent, model and effort, without reading any role file; {} when it can't be read (its
    start says why)."""
    try:
        conf = settings(chain(name))
    except Fail:
        return {}
    return {k: conf[k] for k in ("agent", "model", "effort") if isinstance(conf.get(k), str) and conf[k]}


def check_for_task(name):
    """Refuses what can't be a task's archetype: an unknown or broken one, or a Guide's."""
    levels = chain(name)
    if settings(levels)["kind"] == "guide":
        raise Fail(f"{name} is a Guide's archetype: a task takes a worker or helper one (`shepherdr-task archetypes`).")


def for_task(s, task):
    """The archetype a task's agent starts as (its own, else worker), recorded on the task with its version."""
    name = task.get("archetype") or "worker"
    check_for_task(name)
    a = compose(name)
    if (task.get("archetype"), task.get("archetype_version")) != (name, a["version"]):
        task["archetype"], task["archetype_version"] = name, a["version"]
        s.dirty = True
    return a


def reviewer_file(worker):
    """For a worker archetype that pairs with a reviewer one: that reviewer composed, written where the reviewer can
    read it (the templates folder, which its launch adds). -> its path, or None when it pairs with none."""
    pair = worker["settings"].get("pairs")
    if not pair:
        return None
    r = compose(pair)
    if r["kind"] != "helper":
        raise Fail(f"{worker['name']} pairs with {pair}, which is kind {r['kind']}, not a helper.")
    d = os.path.join(templates.TEMPLATES, ".archetypes")
    path = os.path.join(d, f"{pair}.md")
    os.makedirs(d, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        f.write(r["text"] + "\n")
    os.replace(tmp, path)
    return path


def listing():
    """Every archetype, bases first: compose()'s fields without the text, or {name, origin, error}."""
    found = files()
    out = []
    for name in list(BASES) + sorted(found):
        try:
            a = compose(name)
        except Fail as e:
            out.append({"name": name, "origin": found[name][1], "error": str(e)})
            continue
        out.append({**{k: v for k, v in a.items() if k != "text"}, "pick-when": a["settings"].get("pick-when")})
    return out


def cmd_archetypes(args):
    if getattr(args, "what", None) == "show":
        a = compose(args.name)
        print(json.dumps(a) if args.json else a["text"])
        return 0
    rows = listing()
    if args.json:
        print(json.dumps(rows))
        return 0
    width = max(len(r["name"]) for r in rows)
    chains = max(len(" > ".join(r.get("chain") or [])) for r in rows)
    for r in rows:
        if r.get("error"):
            print(f"{r['name']:<{width}}  {r['origin']}: {r['error']}")
            continue
        print(f"{r['name']:<{width}}  {r['kind']:<6}  {' > '.join(r['chain']):<{chains}}  {r['status']:<6}  {r['version']}  {r['origin']}")
        if r.get("pick-when"):
            print(f"{'':<{width}}  {r['pick-when']}")
    return 0
