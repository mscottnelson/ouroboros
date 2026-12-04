"""Archetypes: the personas a task's agent or a Guide starts as, composed from the most generic up.

An archetype is a Markdown file: frontmatter (name, extends, kind, scope, pick-when, status, and optional pairs,
agent, model, effort, mcp, start) and a body that says only what its level adds. Composing walks `extends` up to a root: the
root's body first, then each child's; settings merge with the child's winning, and `kind` is inherited. The bases
are the role instructions (templates.instructions), so Settings' editors still edit them: `guide` (assistant.md),
`worker` and `reviewer`. Shipped archetypes are the repo's archetypes/ folder, carried inside ouroboros-task as
shipped_archetypes.py so they reach every machine it goes to; the person's own, in ~/.config/ouroboros/archetypes/,
override a shipped one by name. A version is a short hash of the composed text. A Guide starts as its space's
`guide.archetype` setting, Okeanos's as `okeanos` by default (guide).
"""

import hashlib
import json
import os
import re
import shlex

from .base import Fail, HOME
from . import templates
from .shipped_archetypes import ARCHETYPES as SHIPPED

BASES = {"guide": ("assistant", "guide"), "worker": ("worker", "worker"), "reviewer": ("reviewer", "helper")}
KINDS = ("guide", "worker", "helper")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
# an MCP server's name in the managed set (service/mcp/wrap.ts MNAME): no dot, which splits Codex's -c key
MCP_NAME = re.compile(r"[\w-]{1,64}", re.ASCII)
MCP_WORDS = ("guides", "all", "none")
# Not settings: each level's own
OWN_KEYS = ("name", "extends", "status")
# Old names a stored setting or `extends` may still use, each read as its new one when no archetype has the old name
ALIASES = {"yggdrasil": "okeanos"}
# One word each (scope may be a map or list)
WORDS = ("name", "extends", "kind", "status", "pick-when", "pairs", "agent", "model", "effort")


def own_dir():
    """The person's archetypes: $XDG_CONFIG_HOME's when set (absolute), else ~/.config's, as herdr-core's templates."""
    if os.environ.get("OUROBOROS_TASK_ARCHETYPES"):
        return os.environ["OUROBOROS_TASK_ARCHETYPES"]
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


def resolve(name, found=None):
    """The archetype a name means: itself, or the new name of one renamed (ALIASES) when nothing has the old name."""
    found = files() if found is None else found
    return ALIASES[name] if name in ALIASES and name not in BASES and name not in found else name


def chain(name, found=None):
    """The levels from the root up to `name`, each {name, meta, body, origin}; a base's body is None until compose()
    reads it. Raises Fail on an unknown name, a cycle, a missing parent or a kind that changes along the way."""
    found = files() if found is None else found
    name = resolve(name, found)
    if name not in BASES and name not in found:
        raise Fail(f'No archetype "{name}". `ouroboros-task archetypes` lists them.')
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
        for k in WORDS:
            if k in meta and not isinstance(meta[k], str):
                raise Fail(f"{name}'s {k} is {meta[k]!r}: it takes one word.")
        if meta.get("name") not in (None, name):
            raise Fail(f"{name}.md says its name is {meta['name']}.")
        levels.append({"name": name, "meta": meta, "body": body, "origin": found[name][1]})
        parent = resolve(meta.get("extends") or None, found)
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


def compose(name, found=None):
    """{name, kind, chain, status, origin, settings, text, version}: the archetype as an agent starts from it."""
    levels = chain(name, found)
    for lv in levels:
        if lv["body"] is None:
            lv["body"] = templates.instructions(BASES[lv["name"]][0])
    text = "\n\n".join(lv["body"] for lv in levels if lv["body"])
    top, conf = levels[-1], settings(levels)
    return {"name": top["name"], "kind": conf["kind"], "chain": [lv["name"] for lv in levels],
            "status": top["meta"].get("status") or "draft", "origin": top["origin"], "settings": conf, "text": text,
            "version": hashlib.sha256(text.encode()).hexdigest()[:8]}


def identity(name):
    """Its identity paragraph: the first paragraph of its own level's words (a base's: its role file's), up to a blank
    line or the first list item; "" when it can't be read. What a session hears again after compaction (ouro.py)."""
    try:
        top = chain(name)[-1]
    except Fail:
        return ""
    body = top["body"] if top["body"] is not None else templates.instructions(BASES[top["name"]][0])
    lines = []
    for line in body.strip().splitlines():
        if not line.strip() or line.lstrip().startswith(("- ", "* ")):
            break
        lines.append(line.strip())
    return " ".join(lines)


def defaults(name):
    """A task archetype's agent, model and effort, without reading any role file; {} when it can't be read (its
    start says why)."""
    try:
        return favours({"settings": settings(chain(name))})
    except Fail:
        return {}


def mcp_policy(name):
    """What a worker or helper of this archetype gets of the managed MCP set (docs/mcp-apps.md): `all`, `none`, `guides`
    (the default: only Guides) or the servers' names joined by commas. Raises Fail on any other `mcp:`."""
    v = settings(chain(name)).get("mcp")
    if v is None:
        return "guides"
    if isinstance(v, str) and v in MCP_WORDS:
        return v
    if isinstance(v, str) and v.startswith("[") and v.endswith("]"):   # bare words in a flow list: [notes, docs]
        v = [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
    if isinstance(v, list) and not v:
        return "none"
    if isinstance(v, list) and all(isinstance(x, str) and MCP_NAME.fullmatch(x) for x in v):
        return ",".join(v)
    raise Fail(f"{name}'s mcp is {v!r}: it's guides, all, none or a list of the managed servers' names.")


def start_of(name):
    """`lean` or `default` when the archetype says how its Claude worker starts (`start:`, inherited), None when it
    doesn't or can't be read: then the Lean start setting decides (launch.lean_start)."""
    try:
        v = settings(chain(name)).get("start") if name else None
    except Fail:
        return None
    return v if v in ("lean", "default") else None


def mcp_policy_or_default(name):
    """mcp_policy, but never a failure: a start goes on with the default when the archetype can't say."""
    try:
        return mcp_policy(name) if name else "guides"
    except Fail:
        return "guides"


def check_for_task(name):
    """Refuses what can't be a task's archetype: an unknown or broken one, or a Guide's."""
    levels = chain(name)
    if settings(levels)["kind"] == "guide":
        raise Fail(f"{name} is a Guide's archetype: a task takes a worker or helper one (`ouroboros-task archetypes`).")


def for_task(s, task):
    """The archetype a task's agent starts as (its own, else worker), recorded on the task with its version. One that
    can't be used any more (deleted, renamed, made a Guide's since it was picked) never stops a start: the agent
    starts as worker, `fallback` says why, and the task keeps its pick without a version, so putting it back works.
    A share of tasks start on the Reassessor's variant of it (dreams.variant), scored apart by its own version."""
    from .dreams import variant
    name = task.get("archetype") or "worker"
    try:
        check_for_task(name)
        a = variant(name, s.ref(task)) or compose(name)
    except Fail as e:
        if name == "worker":
            raise
        if task.pop("archetype_version", None) is not None:
            s.dirty = True
        return {**compose("worker"), "fallback": f"You start as worker: this task's archetype {name} couldn't be used ({e})"}
    if (task.get("archetype"), task.get("archetype_version")) != (name, a["version"]):
        task["archetype"], task["archetype_version"] = name, a["version"]
        s.dirty = True
    return a


def _write(name, text):
    """A composed archetype where its agent can read it again: the templates folder's .archetypes/ (a reviewer's
    launch adds that folder; a Guide reads it after /clear). -> its path."""
    d = os.path.join(templates.TEMPLATES, ".archetypes")
    path = os.path.join(d, f"{name}.md")
    os.makedirs(d, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        f.write(text + "\n")
    os.replace(tmp, path)
    return path


def reviewer_file(worker):
    """For a worker archetype that pairs with a reviewer one: that reviewer composed, written where the reviewer can
    read it (the templates folder, which its launch adds). -> its path, or None when it pairs with none."""
    pair = worker["settings"].get("pairs")
    if not pair:
        return None
    r = compose(pair)
    if r["kind"] != "helper":
        raise Fail(f"{worker['name']} pairs with {pair}, which is kind {r['kind']}, not a helper.")
    return _write(pair, r["text"])


def root_here():
    """Okeanos's space id, read only on the machine that serves the spaces (launch.spaces_state; the service may be down): of
    its own list, as core/spaces.js everythingOf. Before 3.2 (no "ouroboros" list), only where a ~ space sits beside
    it in the home folder, as the probe names it. None elsewhere: a machine that only runs tasks, or one another
    machine serves, never guesses."""
    from .launch import everything_of, spaces_state, tilde_of
    spaces, current, serving = spaces_state()
    # before 3.2 only where a ~ space sits beside it in the home folder (what machines.py's probe names Everything)
    return everything_of(spaces) if serving and (current or tilde_of(spaces)) else None


def guide_name(space, root=None):
    """The archetype a space's Guide starts as: its settings' `guide.archetype` (spaces -> <id>), else `okeanos`
    for Okeanos's, else None (assistant.md as it is). root: whether the space is Okeanos, when the caller knows
    (the service does); None: root_here. Guides are still known by ouroboros.role=coordinator."""
    from .settings import bare, read_settings
    if not space:
        return None
    sp = (read_settings().get("spaces") or {}).get(bare(space))
    own = sp.get("guide") if isinstance(sp, dict) else None
    name = own.get("archetype") if isinstance(own, dict) else None
    if isinstance(name, str) and name:
        return resolve(name)
    # resolve: a person's own yggdrasil.md, kept from before the rename, is still the root Guide's
    return resolve("yggdrasil") if (root if root is not None else bare(space) == root_here()) else None


def guide(space, root=None, name=None):
    """{name, version, path, text}: a space's Guide archetype composed (name: this one instead), its file written
    (_write); None when it has none. Raises Fail when the one named can't be composed or isn't a Guide's: its start
    takes assistant.md then."""
    name = name or guide_name(space, root)
    if not name:
        return None
    a = compose(name)
    if a["kind"] != "guide":
        raise Fail(f"{name} is kind {a['kind']}: a Guide starts as a guide archetype (`ouroboros-task archetypes`).")
    return {"name": name, "version": a["version"], "path": _write(name, a["text"]), "text": a["text"]}


def _pick_command(space):
    """The agent Settings › Agents picks for the Guide as a command line, when that CLI is installed here (the service's
    start does as much: its per-space chat choice aside, which only it knows); None: the template's own command.
    The most specific level's whole pick, as service/settings.ts role(): a space set to Claude defaults under an
    Everywhere Codex pick must not inherit Codex's model or permissions field by field."""
    from .settings import argv_for, bare, cli_path, LOCAL_MACHINE, read_settings
    d = read_settings()
    own = (d.get("spaces") or {}).get(bare(space)) if space else None
    layers = (own, (d.get("machines") or {}).get(d.get("here") or LOCAL_MACHINE), d.get("everywhere"))
    pick = next((p for p in (l.get("coordinator") if isinstance(l, dict) else None for l in layers) if p is not None), None)
    argv = argv_for(pick) if isinstance(pick, dict) and pick.get("agent") in ("claude", "codex") else None
    return shlex.join(argv) if argv and cli_path(argv[0]) else None


def guide_template(space, name=None):
    """A one-off herdr-core template for a space's Guide: the assistant template's command with the context hooks and
    the Guide's role and MCP wrap on (ouro.command_line), its archetype's words, else the template's own. -> its name (remove it once started:
    templates.TEMPLATES/<name>.md), or None to start from the assistant template as it is (no assistant template with a
    command: nothing to put the hooks on)."""
    try:
        g = guide(space, name=name)
    except Fail:
        g = None
    text = None
    for role in ("assistant", "coordinator"):
        try:
            with open(os.path.join(templates.TEMPLATES, f"{role}.md")) as f:
                text = f.read()
            break
        except OSError:
            continue
    head = templates.FRONT.match(text) if text else None
    cmd = re.search(r"^command:[ \t]*(.+)$", head.group(0), re.M) if head else None
    line = _pick_command(space) or (cmd.group(1).strip() if cmd else None)
    if not line or not (g or head):
        return None
    from .ouro import command_line
    one = f"ouroboros-guide-{os.getpid()}"
    words = g["text"] if g else text[head.end():].strip()
    why = f"as the {g['name']} archetype" if g else "from the assistant template"
    with open(os.path.join(templates.TEMPLATES, f"{one}.md"), "w") as f:
        f.write(f"---\nname: {one}\ndescription: A one-off Guide start {why}, removed after use.\n"
                f"command: {command_line(line, guide=True)}\n---\n{words}\n")
    return one


def favours(a):
    """A composed archetype's agent, model and effort: what a task of it starts on unless it names its own."""
    return {k: a["settings"][k] for k in ("agent", "model", "effort") if isinstance(a["settings"].get(k), str) and a["settings"][k]}


def ignored(a):
    """Which of its favours can't apply, and why, as one line; None when all do."""
    st = favours(a)
    if a["kind"] == "guide":   # a Guide starts on Settings' Guide pick and takes only the archetype's words
        lost, why = list(st), "a Guide starts on Settings' Guide pick"
    else:   # worker_pick applies them only to the CLI the archetype names
        lost = [k for k in ("model", "effort") if k in st and "agent" not in st]
        why = f"no agent: names the CLI {'it is' if len(lost) == 1 else 'they are'} for"
    if not lost:
        return None
    return f"{', '.join(lost[:-1]) + ' and ' if len(lost) > 1 else ''}{lost[-1]} {'is' if len(lost) == 1 else 'are'} ignored: {why}"


def favours_line(a):
    """`archetypes show`'s first line: what it favours, and that a task's own wins or why they're ignored; "" for none."""
    st = favours(a)
    if not st:
        return ""
    words = ", ".join(filter(None, (st.get("agent"), st.get("model") and f"model {st['model']}",
                                    st.get("effort") and f"{st['effort']} effort")))
    why = ignored(a)
    return f"Favours {words}: {why}" if why else f"Favours {words} (a task's own --agent, --model or --effort wins)"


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
        row = {**{k: v for k, v in a.items() if k != "text"}, "pick-when": a["settings"].get("pick-when")}
        st = a["settings"]
        if why := ignored(a):
            row["warning"] = why
        if a["kind"] != "guide" and st.get("mcp"):
            try:
                mcp_policy(name)
            except Fail as e:
                row["warning"] = "; ".join(filter(None, [row.get("warning"), f"{e} It is treated as guides."]))
        if a["kind"] == "guide" and st.get("mcp"):   # a Guide gets the managed set whatever its archetype says
            row["warning"] = "; ".join(filter(None, [row.get("warning"), "mcp is ignored: a Guide always gets the managed MCP set"]))
        out.append(row)
    return out


def cmd_archetypes(args):
    if getattr(args, "what", None) == "guide":   # the service's start and restart.sh: none named prints nothing
        g = guide(args.space, args.root)
        if args.json:
            print(json.dumps(g or {"name": None}))
        elif g:
            print(g["path"])
        return 0
    if getattr(args, "what", None) == "show":
        a = compose(args.name)
        line = favours_line(a)
        print(json.dumps({**a, "favours": favours(a)}) if args.json else f"{line}\n\n{a['text']}" if line else a["text"])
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
        print(f"{r['name']:<{width}}  {r['kind']:<6}  {' > '.join(r['chain']):<{chains}}  {r['status']:<6}  {r['version']}  {r['origin']}{'  ! ' + r['warning'] if r.get('warning') else ''}")
        if r.get("pick-when"):
            print(f"{'':<{width}}  {r['pick-when']}")
    print(f"Yours go in {own_dir()}/<name>.md (one there overrides a shipped one by name).")
    return 0
