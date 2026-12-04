"""The knowledge graph (docs/ouroboros.md, "The knowledge graph: a provider contract"): one JSON request, one JSON
answer, served here by the default file store. The loop itself (Okeanos, streams, spaces, Guides, tasks, agents,
subagents) is modelled in it by derive() and kept current by sync(); everything later reads and writes through it."""
import json
import os
import re
import sys

CONTRACT = "1"
OPS = ("hello", "put", "node", "nodes", "subtree", "open_questions", "decisions", "memory", "plan", "related", "compress")
LOOP_KINDS = {"okeanos", "stream", "space", "guide", "task", "agent", "subagent"}
KINDS = LOOP_KINDS | {"plan", "decision", "question", "memory", "evidence"}
EDGES = {"in-plan", "decides", "answers", "side-of", "after", "supersedes", "cites", "oversees", "in-stream", "in-space"}
LOOP = "loop"  # the scope the loop's own nodes live in


def root():
    if os.environ.get("OUROBOROS_GRAPH"):
        return os.environ["OUROBOROS_GRAPH"]
    from . import base
    if os.environ.get("OUROBOROS_TASK_STORE"):
        return os.path.join(os.path.dirname(base.STORE.rstrip("/")), "graph")
    return os.path.join(base.WHERE.roots["data"], "graph")


def _ekey(e):
    return (e["from"], e["type"], e["to"])


class Store:
    """JSON lines per scope, appended only when a record changes (so `put` is idempotent), read back last-wins.
    Rereads when another process has appended."""

    def __init__(self, path):
        self.path, self.sig, self.nodes, self.edges = path, None, {}, {}

    def _files(self):
        return sorted(f for f in os.listdir(self.path) if f.endswith(".jsonl")) if os.path.isdir(self.path) else []

    def load(self):
        sig = [(f, os.stat(os.path.join(self.path, f)).st_size) for f in self._files()]
        if sig == self.sig:
            return
        self.nodes, self.edges, lines = {}, {}, 0
        for f in self._files():
            with open(os.path.join(self.path, f)) as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue  # a torn last line from a crash
                    lines += 1
                    if "node" in r:
                        self.nodes[r["node"]["id"]] = r["node"]
                    elif "edge" in r:
                        e = r["edge"]
                        if e.get("gone"):
                            self.edges.pop(_ekey(e), None)
                        else:
                            self.edges[_ekey(e)] = {"from": e["from"], "type": e["type"], "to": e["to"], "scope": e.get("scope")}
        self.sig = sig
        if lines > 2 * (len(self.nodes) + len(self.edges)) + 200:
            self._rewrite()

    def _rewrite(self):
        by = {}
        for n in self.nodes.values():
            by.setdefault(n["scope"], []).append({"node": n})
        for e in self.edges.values():
            by.setdefault(e["scope"], []).append({"edge": e})
        for f in self._files():
            if f[:-6] not in by:
                os.unlink(os.path.join(self.path, f))
        for scope, recs in by.items():
            p = self._file(scope)
            with open(p + ".tmp", "w") as fh:
                fh.writelines(json.dumps(r) + "\n" for r in recs)
            os.replace(p + ".tmp", p)
        self.sig = [(f, os.stat(os.path.join(self.path, f)).st_size) for f in self._files()]

    def _file(self, scope):
        return os.path.join(self.path, re.sub(r"[^\w.-]", "_", scope or "_") + ".jsonl")

    def write(self, nodes, edges):
        self.load()
        out = {}
        for n in nodes:
            if self.nodes.get(n["id"]) != n:
                self.nodes[n["id"]] = n
                out.setdefault(n["scope"], []).append({"node": n})
        for e in edges:
            k = _ekey(e)
            scope = e.get("scope") or (self.nodes.get(e["from"]) or {}).get("scope") or "_edges"
            if e.get("gone"):
                if self.edges.pop(k, None):
                    out.setdefault(scope, []).append({"edge": {**e, "scope": scope}})
            elif k not in self.edges:
                self.edges[k] = {"from": e["from"], "type": e["type"], "to": e["to"], "scope": scope}
                out.setdefault(scope, []).append({"edge": self.edges[k]})
        if out:
            os.makedirs(self.path, exist_ok=True)
            for scope, recs in out.items():
                with open(self._file(scope), "a") as fh:
                    fh.write("".join(json.dumps(r) + "\n" for r in recs))
            self.sig = [(f, os.stat(os.path.join(self.path, f)).st_size) for f in self._files()]
        return sum(len(r) for r in out.values())


def _edge(e):
    return {"from": e["from"], "type": e["type"], "to": e["to"]}


def _sorted(nodes):
    return sorted(nodes, key=lambda n: n["id"])


def _words(text):
    return {w for w in re.findall(r"\w+", (text or "").casefold()) if len(w) > 2}


def answer(g, req):
    """One request, one answer: {"error": ...} for a request the contract doesn't take."""
    op = req.get("op") if isinstance(req, dict) else None
    if op not in OPS:
        return {"error": f"unknown operation {op!r}"}
    if op == "hello":
        return {"contract": CONTRACT, "ops": list(OPS)}
    if op == "put":
        nodes, edges = req.get("nodes") or [], req.get("edges") or []
        for n in nodes:
            if not isinstance(n, dict) or not isinstance(n.get("id"), str) or n.get("kind") not in KINDS or not isinstance(n.get("scope"), str):
                return {"error": f"a node needs an id, a kind ({', '.join(sorted(KINDS))}) and a scope: {n!r}"}
        for e in edges:
            if not isinstance(e, dict) or e.get("type") not in EDGES or not all(isinstance(e.get(k), str) for k in ("from", "to")):
                return {"error": f"an edge needs from, to and a type ({', '.join(sorted(EDGES))}): {e!r}"}
        return {"changed": g.write(nodes, edges)}
    g.load()
    N, E = g.nodes, [_edge(e) for e in g.edges.values()]
    scope = req.get("scope")
    inscope = [n for n in N.values() if scope is None or n["scope"] == scope]
    if op == "node":
        return {"node": N.get(req.get("id"))}
    if op == "nodes":
        return {"nodes": _sorted(n for n in inscope if all(req.get(k) is None or n.get(k) == req[k] for k in ("kind", "state")))}
    if op == "open_questions":
        return {"nodes": _sorted(n for n in inscope if n["kind"] == "question" and n.get("state") == "open")}
    if op == "decisions":
        s = req.get("settled")
        return {"nodes": _sorted(n for n in inscope if n["kind"] == "decision"
                                 and (s is None or (n.get("state") == "settled") == bool(s)))}
    if op == "memory":
        want = _words(req.get("text"))
        hits = [(len(want & _words(n.get("text"))), n) for n in inscope if n["kind"] == "memory"]
        hits = sorted((h for h in hits if h[0]), key=lambda h: (not h[1].get("pinned"), -h[0], h[1]["id"]))
        return {"nodes": [n for _, n in hits[:int(req.get("limit") or 5)]]}
    if op in ("subtree", "plan"):
        start = req.get("id")
        if op == "plan":
            ids = {e["from"] for e in E if e["type"] == "in-plan" and e["to"] == start}
            keep = ids | {start}
            return {"plan": N.get(start), "nodes": _sorted(N[i] for i in ids if i in N),
                    "edges": [e for e in E if e["from"] in keep and e["to"] in keep]}
        down, ids, todo = req.get("edge") or "oversees", set(), [start]
        while todo:
            i = todo.pop()
            if i in ids or i not in N:
                continue
            ids.add(i)
            todo += [e["to"] for e in E if e["type"] == down and e["from"] == i]
        return {"nodes": _sorted(N[i] for i in ids), "edges": [e for e in E if e["from"] in ids and e["to"] in ids]}
    if op == "related":
        i, t = req.get("id"), req.get("edge")
        near = {e["to"] if e["from"] == i else e["from"] for e in E if i in (e["from"], e["to"]) and (t is None or e["type"] == t)}
        return {"nodes": _sorted(N[x] for x in near if x in N and x != i)}
    # compress: proposals only, never applied here (the Gardener's go through the checker)
    props, seen = [], {}
    for n in _sorted(inscope):
        key = json.dumps({k: v for k, v in n.items() if k != "id"}, sort_keys=True)
        if key in seen:
            props.append({"drop": n["id"], "why": "duplicate", "of": seen[key]})
        else:
            seen[key] = n["id"]
    ids = {n["id"] for n in inscope}
    props += [{"drop": e["to"], "why": "superseded", "of": e["from"]} for e in E
              if e["type"] == "supersedes" and e["to"] in ids and e["from"] in ids]
    return {"proposals": props}


def serve(g, stdin, stdout):
    """The provider protocol: JSON lines in, one JSON line out for each."""
    for line in stdin:
        if not line.strip():
            continue
        try:
            a = answer(g, json.loads(line))
        except ValueError as e:
            a = {"error": f"not JSON: {e}"}
        stdout.write(json.dumps(a) + "\n")
        stdout.flush()


# ---- the loop's own nodes -----------------------------------------------------------------------------------------

def derive(lists, guides, terms, machine):
    """The loop as nodes and edges: from task lists (store.read_list's), Guides (machines.directory's rows) and this
    machine's terminals (hc ls). Ids: okeanos, stream:<id>, space:<id>, guide:<target>, task:<KEY>,
    agent:<machine>/<address>."""
    term = {t["address"]: t for t in terms}
    nodes, edges = {}, []

    def node(id, kind, **f):
        nodes[id] = {"id": id, "kind": kind, "scope": LOOP, **{k: v for k, v in f.items() if v is not None}}

    def edge(a, t, b):
        if {"from": a, "type": t, "to": b} not in edges:
            edges.append({"from": a, "type": t, "to": b})

    gid, by_space = {}, {}
    for g in guides:
        local = not g.get("route")
        state = (term.get(g["address"]) or {}).get("status") or "live" if local else "live"
        i = "okeanos" if g.get("role") == "everything" else f"guide:{g['target']}"
        node(i, "okeanos" if i == "okeanos" else "guide", state=state, machine=g.get("machine"), address=g["target"])
        if g.get("space"):
            node(f"space:{g['space']}", "space", name=g.get("space_name"), machine=g.get("machine"))
            edge(i, "in-space", f"space:{g['space']}")
            if g.get("stream"):
                node(f"stream:{g['stream']}", "stream", machine=g.get("machine"))
                edge(f"space:{g['space']}", "in-stream", f"stream:{g['stream']}")
        if local:
            gid[g["address"]] = i
            by_space.setdefault(g.get("space"), i)
    if "okeanos" in nodes:
        for i in nodes:
            if nodes[i]["kind"] == "guide":
                edge("okeanos", "oversees", i)

    agent = {}
    for lst in lists:
        prefix = lst.get("prefix") or "T"
        for t in lst.get("tasks") or []:
            key = f"task:{prefix}-{t['id']}"
            node(key, "task", title=t.get("title"), state=t.get("state"), machine=machine, space=t.get("space"))
            a = (t.get("agents") or [])[-1:]
            g = gid.get(a[0].get("parent")) if a else None
            g = g or by_space.get(t.get("space"))
            if g:
                edge(g, "oversees", key)
            if a and a[0].get("address"):
                ad = a[0]["address"]
                aid = f"agent:{machine}/{ad}"
                live = term.get(ad)
                node(aid, "agent", state=(live or {}).get("status") or ("live" if live else "gone"), machine=machine,
                     address=ad, harness=a[0].get("agent"))
                edge(key, "oversees", aid)
                if live and t.get("state") not in ("done", "archived"):
                    agent[ad] = aid
            for d in t.get("after") or []:
                edge(key, "after", f"task:{prefix}-{d}" if isinstance(d, int) or str(d).isdigit() else f"task:{d}")

    grew = True
    while grew:  # subagents: terminals started by an agent, or by one of its subagents
        grew = False
        for ad, t in term.items():
            if ad not in agent and ad not in gid and t.get("parent") in agent:
                aid = f"agent:{machine}/{ad}"
                node(aid, "subagent", state=t.get("status") or "live", machine=machine, address=ad, name=t.get("name"))
                edge(agent[t["parent"]], "oversees", aid)
                agent[ad], grew = aid, True
    return {"nodes": list(nodes.values()), "edges": edges}


def sync(g, derived):
    """Put the derived loop; a loop node it no longer holds stays, as state gone. Returns how many records changed."""
    g.load()
    have = {n["id"] for n in derived["nodes"]}
    gone = [{**n, "state": "gone"} for n in g.nodes.values()
            if n["scope"] == LOOP and n["id"] not in have and n.get("state") != "gone"]
    return g.write(derived["nodes"] + gone, derived["edges"])


def live():
    """derive() over this machine as it is now."""
    from . import base, machines, store
    lists = [d for d in (store.read_list(p) for p in store.store_files()) if store.is_task_list(d)]
    try:
        _, guides = machines.directory()
    except Exception:  # an unreachable link still leaves this machine's own loop
        guides = []
    terms = [t for t in ((base.hc_json("ls") or {}).get("terminals") or []) if "/" not in t["address"]]
    here = next((g.get("machine") for g in guides if not g.get("route") and g.get("machine")), None)
    return derive(lists, guides, terms, here or __import__("socket").gethostname().split(".")[0])


def cmd_graph(args):
    g = Store(root())
    if args.op == "sync":
        print(json.dumps({"changed": sync(g, live())}))
        return 0
    if args.op == "serve":
        serve(g, sys.stdin, sys.stdout)
        return 0
    req = {"op": args.op}
    if args.op == "put":
        body = json.load(sys.stdin)
        req.update(nodes=body.get("nodes"), edges=body.get("edges"))
    for k in ("id", "scope", "kind", "state", "text", "limit", "edge"):
        if getattr(args, k, None) is not None:
            req[k] = getattr(args, k)
    if args.settled:
        req["settled"] = args.settled == "yes"
    a = answer(g, req)
    print(json.dumps(a))
    return 1 if "error" in a else 0
