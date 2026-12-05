"""Streams' lead Guides and their memory (docs/ouroboros.md "Shape", unit 4.2). A stream is a sidebar section (the
"ouroboros" document's "spaces-chat"); its lead Guide is a Guide terminal labelled ouroboros.stream=<id>, and its
memory is the graph's `memory` nodes in scope stream:<id>."""
import hashlib
import json
import os

from .base import Fail, run

LEAD = "lead"   # a stream's lead Guide's archetype (archetypes/lead.md)


def _bar():
    """The sidebar's shared data: this machine's own document when it serves, else the serving machine's (asked over
    its link; {} when it can't be reached)."""
    from .launch import _core_file, _dict
    from .machines import connected_machines, host_of
    docs = _core_file("docs.json")
    core = _dict(_core_file("core.json")).get("id")
    host = host_of(docs, core)
    if not host or host == core:
        return _dict(docs, "ouroboros", "value", "spaces-chat")
    on = next((m["name"] for m in connected_machines() if m.get("id") == host and m.get("state") == "connected"), None)
    if not on:
        return {}
    from .carry_over import failed, rpc, SESSION
    try:
        [d] = rpc(SESSION, [("doc.get", {"name": "ouroboros", "on": on})], timeout=5)
    except Fail:
        return {}
    return {} if failed(d) else _dict(d, "value", "spaces-chat")


def streams():
    """Every stream: [{id, name, machine, spaces, parent?}]; a space id there is "<machine>/<id>" for another machine's
    than the serving one."""
    return [s for s in _bar().get("sections") or [] if isinstance(s, dict) and s.get("id")]


def stream_of(space):
    """The stream a space of this machine is filed in, or None (space ids are random, so the bare id is enough)."""
    from .settings import bare
    return next((s for s in streams() if space and space in map(bare, s.get("spaces") or [])), None)


def find(ref):
    """A stream by id or name; Fail when there's none."""
    s = next((s for s in streams() if ref in (s["id"], s.get("name"))), None)
    if not s:
        raise Fail(f"No stream {ref!r} here. The sidebar's streams: {', '.join(x.get('name') or x['id'] for x in streams()) or 'none'}.")
    return s


def guide_of(stream_id):
    """A live lead Guide's address for the stream, or None."""
    from . import base
    ls = (base.hc_json("ls", "--label", f"ouroboros.stream={stream_id}") or {}).get("terminals") or []
    return next((t["address"] for t in ls if (t.get("labels") or {}).get("ouroboros.stream") == stream_id
                 and not (t.get("labels") or {}).get("ouroboros.dreamer")
                 and t.get("state") == "live" and "/" not in t["address"]), None)


def start_guide(ref, message=None):
    """Starts the stream's lead Guide on this machine, as the `lead` archetype, unless one is live. -> its address."""
    s = find(ref)
    had = guide_of(s["id"])
    if had:
        return had
    from . import archetypes, templates
    from .settings import start_folder
    one = archetypes.guide_template(None, name=LEAD)
    try:
        r = run(["hc", "run", "--bg", "--json", "--keep", "--no-parent", "--cwd", start_folder(),
                 "--label", "ouroboros.role=coordinator", "--label", f"ouroboros.stream={s['id']}",
                 one or "assistant", *([message] if message else [])])
    finally:
        if one:
            os.remove(os.path.join(templates.TEMPLATES, f"{one}.md"))
    try:
        new = json.loads(r.stdout or "{}").get("address") if r.returncode == 0 else None
    except ValueError:
        new = None
    if not new:
        raise Fail(f"The stream's Guide didn't start: {(r.stderr or r.stdout).strip() or 'hc gave no address'}")
    return new


def _scope(stream=None):
    """stream:<id> for the named stream, else the calling agent's own."""
    if stream:
        return f"stream:{find(stream)['id']}"
    from .ouro import who
    w = who(os.environ.get("HC_TERMINAL_ID"))
    if not w.get("stream"):
        raise Fail("You aren't in a stream: name one with --stream.")
    return f"stream:{w['stream']}"


def remember(text, stream=None, pin=False):
    """Writes a memory entry to the stream's scope; the same words again change nothing. -> its node."""
    from . import graph
    text = " ".join(str(text).split())
    if not text:
        raise Fail("Give the memory's words.")
    scope = _scope(stream)
    node = {"id": "memory:" + hashlib.sha1(f"{scope}\n{text}".encode()).hexdigest()[:12], "kind": "memory",
            "scope": scope, "text": text}
    if pin or ((graph.ask(graph.client(), {"op": "node", "id": node["id"]}) or {}).get("node") or {}).get("pinned"):
        node["pinned"] = True
    a = graph.ask(graph.client(), {"op": "put", "nodes": [node]}) or {}
    if "error" in a:
        raise Fail(f"The graph refused it: {a['error']}")
    return node


def recall(text, stream=None, limit=5):
    """The stream's memory entries matching the words, pinned first."""
    from . import graph
    a = graph.ask(graph.client(), {"op": "memory", "scope": _scope(stream), "text": text, "limit": limit}) or {}
    return a.get("nodes") or []


def cmd_stream(args):
    addr = start_guide(args.stream, args.message)
    print(json.dumps({"address": addr}) if args.json else f"The stream's Guide is {addr}.")
    return 0


def cmd_memory(args):
    if args.op == "add":
        n = remember(args.text, args.stream, args.pin)
        print(json.dumps(n) if args.json else f"Kept in {n['scope']}.")
        return 0
    hits = recall(args.text, args.stream, args.limit)
    print(json.dumps({"nodes": hits}) if args.json else "\n".join(f"- {n['text']}" for n in hits) or "Nothing matches.")
    return 0
