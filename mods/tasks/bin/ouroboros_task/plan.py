"""L6: the plan record (docs/ouroboros.md "The loop"), the outer loop's ledger in the knowledge graph: a plan over its
tasks, the batch's answers (`me`), the Guide's own decisions (`self`, with why) and what is parked. Task state is never
copied: `show` reads it from the task lists, so a Guide rebuilds from it after a restart or compaction."""
import json
import os

from . import graph
from .base import Fail


def _ask(g, req, wait=None):
    a = graph.ask(g, req, wait)
    if a is None:
        raise Fail("the graph provider didn't answer")
    if "error" in a:
        raise Fail(a["error"])
    return a


def _put(g, nodes, edges=()):
    _ask(g, {"op": "put", "nodes": list(nodes), "edges": list(edges)})


def _plan(g, pid):
    p = _ask(g, {"op": "node", "id": pid}).get("node")
    if not p or p.get("kind") != "plan":
        raise Fail(f"no plan {pid}")
    return p


def _tasks(text):
    return [k.strip() for k in str(text or "").split(",") if k.strip()]


def _in(pid, ids):
    return [{"from": f"task:{k}" if not k.startswith("task:") else k, "type": "in-plan", "to": pid} for k in ids]


def new(g, title, space, tasks):
    title = " ".join(str(title or "").split())
    if not title or not space:
        raise Fail('plan new "<title>" --space <your space>')
    have = {n["id"] for n in _ask(g, {"op": "nodes", "scope": space, "kind": "plan"})["nodes"]}
    n = len(have) + 1
    while f"plan:{space}/{n}" in have:
        n += 1
    pid = f"plan:{space}/{n}"
    _put(g, [{"id": pid, "kind": "plan", "scope": space, "title": title, "state": "open", "space": space}], _in(pid, tasks))
    return pid


def add(g, pid, tasks):
    _plan(g, pid)
    _put(g, [], _in(pid, tasks))


def _child(g, pid, kind, node):
    p = _plan(g, pid)
    n = len(_ask(g, {"op": "plan", "id": pid})["nodes"]) + 1
    i = f"{pid}/{kind[0]}{n}"
    _put(g, [{"id": i, "kind": kind, "scope": p["scope"], **{k: v for k, v in node.items() if v not in (None, "", [])}}],
         [{"from": i, "type": "in-plan", "to": pid}])
    return i


def decide(g, pid, text, by, why=None):
    if by not in ("me", "self"):
        raise Fail("--by me (the person's answer) or self (your own call, with --why)")
    if by == "self" and not why:
        raise Fail("a decision of your own needs --why")
    return _child(g, pid, "decision", {"text": text, "by": by, "why": why, "state": "settled"})


def park(g, pid, text, tasks, options=None, recommend=None):
    return _child(g, pid, "question", {"text": text, "state": "parked", "tasks": tasks, "options": options,
                                       "recommend": recommend})


def close(g, pid):
    _put(g, [{**_plan(g, pid), "state": "closed"}])


def open_plans(g, space, wait=None):
    a = graph.ask(g, {"op": "nodes", "scope": space, "kind": "plan", "state": "open"}, wait)
    return (a or {}).get("nodes") or []


def task_states():
    """KEY -> {title, state}, from every task list on this machine: the truth the plan never copies."""
    from . import store
    out = {}
    for p in store.store_files():
        d = store.read_list(p)
        prefix = d.get("prefix") or store.auto_prefix(os.path.basename(d["folder"]))
        for t in d["tasks"]:
            if isinstance(t, dict) and "id" in t:
                out[f"{prefix}-{t['id']}"] = {"title": t.get("title"), "state": t.get("state")}
    return out


def show(g, pid):
    a = _ask(g, {"op": "plan", "id": pid})
    if not a.get("plan"):
        raise Fail(f"no plan {pid}")
    now = task_states()
    keys = sorted(e["from"][5:] for e in a["edges"] if e["type"] == "in-plan" and e["to"] == pid and e["from"].startswith("task:"))
    tasks = [{"ref": k, **now.get(k, {"title": None, "state": "not on this machine"})} for k in keys]
    by = lambda kind: [n for n in a["nodes"] if n["kind"] == kind]
    return {"plan": a["plan"], "tasks": tasks, "decisions": by("decision"),
            "parked": [q for q in by("question") if q.get("state") == "parked"]}


def bearings(space, wait=graph.HOOK_WAIT):
    """A Guide's SessionStart line: its open plans by id and title, and nothing more."""
    if not space:
        return ""
    g = graph.client()
    try:
        plans = open_plans(g, space, wait)
    finally:
        if isinstance(g, graph.Client):
            g.close()
    if not plans:
        return ""
    names = ", ".join(f'{p["id"]} "{p.get("title")}"' for p in plans)
    return f"Open plans: {names}. Rebuild each from `ouroboros-task plan show <id>` and git log, never from memory."


# What a Guide needs once it has a plan, given by `plan new` rather than seeded at every start.
NEXT = ("Before building, ask the person once, in one question card: every question whose answer changes the plan, every "
        "permission it needs through its end (merge, push, anything outward-facing), and each fork you expect with the "
        "option you'll take. Log each answer: `plan decide {p} \"<answer>\" --by me`. An unanswered question takes its "
        "proposed default; an unanswered permission is not granted. A worker's needs-input comes to you, never straight "
        "to the person. A later gap with a safe option (reversible, in scope, no contract or security change): take it, "
        "`plan decide {p} \"<choice>\" --by self --why \"<why>\"`. Otherwise `plan park {p} \"<question>\" --tasks <held> "
        "--options a,b --recommend a`, finish the rest and put it in your report. `plan close {p}` when it's done.")


def _text(r):
    if "plan" not in r:
        return json.dumps(r)
    p = r["plan"]
    out = [f'{p["id"]} "{p.get("title")}" ({p.get("state")})']
    out += [f'  {t["ref"]} {t["state"]}' + (f': {t["title"]}' if t.get("title") else "") for t in r["tasks"]]
    out += [f'  decided ({d["by"]}): {d.get("text")}' + (f' (why: {d["why"]})' if d.get("why") else "") for d in r["decisions"]]
    out += [f'  parked: {q.get("text")} [{", ".join(q.get("tasks") or [])}]' for q in r["parked"]]
    return "\n".join(out)


def cmd_plan(args):
    g = graph.client()
    try:
        if args.what == "new":
            pid = new(g, args.text, args.space, _tasks(args.tasks))
            r = {"id": pid, "next": NEXT.format(p=pid)}
        elif args.what == "add":
            add(g, args.id, _tasks(args.tasks))
            r = {"id": args.id}
        elif args.what == "decide":
            r = {"id": decide(g, args.id, args.text, args.by, args.why)}
        elif args.what == "park":
            r = {"id": park(g, args.id, args.text, _tasks(args.tasks), _tasks(args.options) or None, args.recommend)}
        elif args.what == "close":
            close(g, args.id)
            r = {"id": args.id}
        elif args.what == "list":
            r = {"plans": open_plans(g, args.space) if args.space else []}
        else:
            r = show(g, args.id)
    finally:
        if isinstance(g, graph.Client):
            g.close()
    if args.json:
        print(json.dumps(r))
    elif args.what == "show":
        print(_text(r))
    elif args.what == "list":
        print("\n".join(f'{p["id"]} "{p.get("title")}"' for p in r["plans"]))
    else:
        print("\n".join(filter(None, (r["id"], r.get("next")))))
    return 0
