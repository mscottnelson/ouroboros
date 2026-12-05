"""Scope follows selection, for the agents (docs/ouroboros.md "Scope follows selection"): what a Guide or Okeanos is
told of tasks comes from the graph's subtree of its node, and escalation climbs one level of the tree at a time."""
import time

from . import graph

GUIDE_CAP = 300    # a Guide's own tasks, in characters
OKEANOS_CAP = 400  # Okeanos's cross-stream summary, at SessionStart and in each overview message
SHUT = ("done", "archived", "gone")


def _ask(g, req, end):
    """One request within what is left of the hook's one wait (end: a monotonic deadline)."""
    return graph.ask(g, req, max(0.0, end - time.monotonic())) or {}


def _tasks(nodes):
    return [n for n in nodes if n.get("kind") == "task" and n.get("state") not in SHUT]


def _counts(tasks):
    """'2 need you, 3 running, 1 ready' from task nodes, needs-you first."""
    need = sum(1 for t in tasks if t.get("needs"))
    by = {}
    for t in tasks:
        if not t.get("needs"):
            by[t.get("state") or "todo"] = by.get(t.get("state") or "todo", 0) + 1
    words = ([f"{need} need{'s' if need == 1 else ''} you"] if need else []) + \
        [f"{n} {s.replace('todo', 'to do')}" for s, n in sorted(by.items(), key=lambda x: (-x[1], x[0]))]
    return ", ".join(words)


def _fit(head, items, cap, more="+{} more"):
    """head plus as many items as fit in cap characters, then how many were left out."""
    out = head
    for i, it in enumerate(items):
        tail = f"; {more.format(len(items) - i - 1)}" if i < len(items) - 1 else ""
        nxt = f"{out}{'; ' if out != head else ''}{it}"
        if len(nxt + tail) > cap:
            return f"{out}{'; ' if out != head else ''}{more.format(len(items) - i)}"
        out = nxt
    return out


def guide_line(nodes, cap=GUIDE_CAP):
    """A Guide's own tasks in one line: the counts, then the titles of those that need it."""
    tasks = _tasks(nodes)
    if not tasks:
        return ""
    names = [f'"{t.get("title") or t["id"][5:]}"' for t in tasks if t.get("needs")]
    head = f"Your tasks: {_counts(tasks)}" + (". Needing you: " if names else ".")
    return _fit(head, names, cap) if names else head


def groups(nodes, edges):
    """Okeanos's subtree by stream: {name: [task nodes]}; a Guide in no stream counts under its space's name."""
    by_id = {n["id"]: n for n in nodes}
    owner = {e["to"]: by_id.get(e["from"]) for e in edges if e["type"] == "oversees" and e["to"].startswith("task:")}
    out = {}
    for t in _tasks(nodes):
        gd = owner.get(t["id"]) or {}
        name = gd.get("stream_name") or gd.get("stream") or gd.get("name") or gd.get("space") or "no Guide"
        out.setdefault(name, []).append(t)
    return out


def summary(by, cap=OKEANOS_CAP):
    """One line across streams, those with the most needing the person first: {name: [task nodes]} -> text."""
    if not by:
        return ""
    rank = sorted(by.items(), key=lambda kv: (-sum(1 for t in kv[1] if t.get("needs")), -len(kv[1]), kv[0]))
    need = sum(1 for _, ts in rank for t in ts if t.get("needs"))
    head = f"Across your streams ({need} need{'s' if need == 1 else ''} you): "
    return _fit(head, [f"{name}: {_counts(ts)}" for name, ts in rank], cap, "+{} more streams")


def line(w, address, wait=graph.HOOK_WAIT, g=None):
    """The SessionStart line of a Guide's scope: Okeanos a cross-stream summary, a stream's lead its stream's tasks, a
    space's Guide its own; "" for anyone else, or a graph that doesn't answer in time."""
    if w.get("kind") != "guide" or not address:
        return ""
    own, end = g is None, time.monotonic() + wait
    try:
        g = g or graph.client()
        if w.get("lead"):  # a stream's lead: the tasks of its stream's Guides, from Okeanos's subtree
            top = _ask(g, {"op": "subtree", "id": "okeanos"}, end)
            mine = {n["id"] for n in top.get("nodes") or [] if n.get("kind") == "guide" and n.get("stream") == w.get("stream")}
            ids = {e["to"] for e in top.get("edges") or [] if e["type"] == "oversees" and e["from"] in mine}
            return guide_line([n for n in top.get("nodes") or [] if n["id"] in ids])
        me = (_ask(g, {"op": "node", "id": f"guide:{address}"}, end).get("node") or
              _ask(g, {"op": "node", "id": "okeanos"}, end).get("node") or {})
        if me.get("address") != address:
            return ""
        sub = _ask(g, {"op": "subtree", "id": me["id"]}, end)
        nodes = sub.get("nodes") or []
        if me["kind"] == "okeanos":
            return summary(groups(nodes, sub.get("edges") or []))
        return guide_line(nodes)
    except Exception:  # the graph never holds up a start
        return ""
    finally:
        if own and isinstance(g, graph.Client):  # g is only bound once client() returned
            g.close()


def up(space, every):
    """Who hears what a space's Guide can't take (none live, or stuck at its own start): its stream's live lead, unless
    it is stuck at its own start too, else Okeanos (every: its space id). -> an address, or None."""
    from .agents import startup_asked
    from .base import hc_json
    from .launch import coordinator_in
    from . import streams
    try:
        st = streams.stream_of(space)
        lead = streams.guide_of(st["id"]) if st else None
        if lead and startup_asked([hc_json("get", lead) or {}]):
            lead = None
    except Exception:  # an unreadable sidebar still leaves Okeanos
        lead = None
    return lead or (coordinator_in(every) if every and every != space else None)


EVENTS = {"needs-you": ("needs you", "need you"), "failed": ("failed", "failed"),
          "accept-failed": ("accept command failed", "accept commands failed")}


def overview(entries, cap=OKEANOS_CAP):
    """Okeanos's overview of task news its spaces' Guides already had: one line counting it by stream, never a line a
    task. entries: [{stream, event}] -> text."""
    by = {}
    for x in entries:
        ev = by.setdefault(x.get("stream") or "?", {})
        ev[x.get("event")] = ev.get(x.get("event"), 0) + 1
    rank = sorted(by.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))
    items = [f"{name}: " + ", ".join(f"{n} {EVENTS.get(e, (str(e), str(e)))[n != 1]}" for e, n in sorted(ev.items()))
             for name, ev in rank]
    return _fit("Task news its Guides have, by stream: ", items, cap, "+{} more streams")
