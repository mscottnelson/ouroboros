"""Streams' lead Guides and their memory (docs/ouroboros.md "Shape", unit 4.2). A stream is a sidebar section (the
"ouroboros" document's "spaces-chat"); its lead Guide is a Guide terminal labelled ouroboros.stream=<id>, and its
memory is the graph's `memory` nodes in scope stream:<id>."""
import hashlib
import json
import os

from .base import Fail, HOME, run


def streams():
    """This machine's streams: [{id, name, spaces, parent?}] from the sidebar's shared data."""
    from .launch import _core_file, _dict
    bar = _dict(_core_file("docs.json"), "ouroboros", "value", "spaces-chat")
    return [s for s in bar.get("sections") or [] if isinstance(s, dict) and s.get("id") and not s.get("machine")]


def stream_of(space):
    """The stream a space is filed in, or None."""
    return next((s for s in streams() if space and space in (s.get("spaces") or [])), None)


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
    return next((t["address"] for t in ls if (t.get("labels") or {}).get("ouroboros.stream") == stream_id), None)


def start_guide(ref, message=None):
    """Starts the stream's lead Guide on this machine, as the `guide` archetype, unless one is live. -> its address."""
    s = find(ref)
    had = guide_of(s["id"])
    if had:
        return had
    from . import archetypes, templates
    one = archetypes.guide_template(None, name="guide")
    try:
        r = run(["hc", "run", "--bg", "--json", "--keep", "--no-parent", "--cwd", HOME,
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
            "scope": scope, "text": text, **({"pinned": True} if pin else {})}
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
