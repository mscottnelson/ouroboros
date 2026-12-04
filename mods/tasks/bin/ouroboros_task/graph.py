"""The knowledge graph (docs/ouroboros.md, "The knowledge graph: a provider contract"): one JSON request, one JSON
answer, served here by the default file store. The loop itself (Okeanos, streams, spaces, Guides, tasks, agents,
subagents) is modelled in it by derive() and kept current by sync(); everything later reads and writes through it."""
import contextlib
import fcntl
import json
import os
import re
import sys
import urllib.parse

CONTRACT = "1"
OPS = ("hello", "put", "node", "nodes", "subtree", "open_questions", "decisions", "memory", "plan", "related", "compress",
       "graph", "changes")
LOOP_KINDS = {"okeanos", "stream", "space", "guide", "task", "agent", "subagent"}
KINDS = LOOP_KINDS | {"plan", "decision", "question", "memory", "evidence"}
EDGES = {"in-plan", "decides", "answers", "side-of", "after", "supersedes", "cites", "oversees", "in-stream", "in-space"}
LOOP_EDGES = {"oversees", "in-space", "in-stream", "after"}  # the edges sync derives, and retracts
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
    """JSON lines per scope, appended only when a record changes (so `put` is idempotent). Each line carries a
    sequence number and the highest wins, whichever file holds it. Writes and compaction hold one lock; reads take
    none and reread when a file has changed."""

    def __init__(self, path):
        self.path, self.sig, self.seq, self.nodes, self.edges = path, None, 0, {}, {}

    def _files(self):
        return sorted(f for f in os.listdir(self.path) if f.endswith(".jsonl")) if os.path.isdir(self.path) else []

    def _sig(self):
        out = []
        for f in self._files():
            try:
                st = os.stat(os.path.join(self.path, f))
            except FileNotFoundError:
                continue
            out.append((f, st.st_size, st.st_mtime_ns, st.st_ino))
        return out

    @contextlib.contextmanager
    def _lock(self):
        os.makedirs(self.path, exist_ok=True)
        with open(os.path.join(self.path, ".lock"), "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield

    def _read(self):
        """Reread if anything changed; returns how many lines the files hold, or None when nothing changed."""
        sig = self._sig()
        if sig == self.sig:
            return None
        best, lines = {}, 0
        for f, *_ in sig:
            try:
                fh = open(os.path.join(self.path, f))
            except FileNotFoundError:
                continue
            with fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                        key = ("n", r["node"]["id"]) if "node" in r else ("e",) + _ekey(r["edge"])
                    except (ValueError, KeyError, TypeError):
                        continue  # a torn line from a crash
                    lines += 1
                    if key not in best or r.get("at", 0) >= best[key].get("at", 0):
                        best[key] = r
        self.nodes, self.edges = {}, {}
        for key, r in best.items():
            self.seq = max(self.seq, r.get("at", 0))
            if key[0] == "n":
                self.nodes[key[1]] = r["node"]
            elif not r["edge"].get("gone"):
                self.edges[key[1:]] = r["edge"]
        self.sig = sig
        return lines

    def load(self):
        lines = self._read()
        if lines and lines > 2 * (len(self.nodes) + len(self.edges)) + 200:
            self.compact()

    def compact(self):
        """One line per live record; another writer's appends are read under the lock first, so none is lost."""
        with self._lock():
            self.sig = None
            self._read()
            by = {}
            for n in self.nodes.values():
                by.setdefault(self._file(n["scope"]), []).append({"at": self.seq, "node": n})
            for e in self.edges.values():
                by.setdefault(self._file(e["scope"]), []).append({"at": self.seq, "edge": e})
            for p, recs in by.items():
                with open(p + ".tmp", "w") as fh:
                    fh.writelines(json.dumps(r) + "\n" for r in recs)
                os.replace(p + ".tmp", p)
            for f in self._files():
                if os.path.join(self.path, f) not in by:
                    os.unlink(os.path.join(self.path, f))
            self.sig = self._sig()

    def _file(self, scope):
        return os.path.join(self.path, urllib.parse.quote(scope, safe="") + ".jsonl")

    def write(self, nodes, edges):
        with self._lock():
            self._read()
            out = {}

            def rec(scope, kind, r):
                self.seq += 1
                out.setdefault(self._file(scope), []).append({"at": self.seq, kind: r})

            for n in nodes:
                if self.nodes.get(n["id"]) != n:
                    self.nodes[n["id"]] = n
                    rec(n["scope"], "node", n)
            for e in edges:
                k = _ekey(e)
                scope = e.get("scope") or (self.nodes.get(e["from"]) or {}).get("scope") or "_edges"
                if e.get("gone"):
                    if self.edges.pop(k, None):
                        rec(scope, "edge", {**_edge(e), "scope": scope, "gone": True})
                elif k not in self.edges:
                    self.edges[k] = {**_edge(e), "scope": scope}
                    rec(scope, "edge", self.edges[k])
            for p, recs in out.items():
                with open(p, "a+b") as fh:
                    torn = False
                    if fh.seek(0, 2):
                        fh.seek(-1, 2)
                        torn = fh.read(1) != b"\n"
                    fh.write((("\n" if torn else "") + "".join(json.dumps(r) + "\n" for r in recs)).encode())
            if out:
                self.sig = self._sig()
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
            if not isinstance(n, dict) or not isinstance(n.get("id"), str) or n.get("kind") not in KINDS or not n.get("scope") or not isinstance(n["scope"], str):
                return {"error": f"a node needs an id, a kind ({', '.join(sorted(KINDS))}) and a scope: {n!r}"}
        for e in edges:
            if not isinstance(e, dict) or e.get("type") not in EDGES or not all(isinstance(e.get(k), str) for k in ("from", "to")):
                return {"error": f"an edge needs from, to and a type ({', '.join(sorted(EDGES))}): {e!r}"}
        return {"changed": g.write(nodes, edges)}
    g.load()
    N, E = g.nodes, [_edge(e) for e in g.edges.values()]
    scope = req.get("scope")
    inscope = [n for n in N.values() if scope is None or n["scope"] == scope]
    if op == "changes":  # the change feed: `at` moves whenever any write lands, here or from another process
        since = req.get("since")
        return {"at": g.seq, "changed": not isinstance(since, int) or g.seq > since}
    if op == "graph":
        ids = {n["id"] for n in inscope}
        return {"at": g.seq, "nodes": _sorted(inscope), "edges": [e for e in E if e["from"] in ids and e["to"] in ids]}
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
        t = term.get(g["address"])
        state = ((t.get("status") or "live") if t else "gone") if local else "live"
        i = "okeanos" if g.get("role") == "everything" else f"guide:{g['target']}"
        # a space id is its machine's own: one reached over a link carries the route, as the web app's place id does
        sp = g.get("space") and (f"{g['route']}/{g['space']}" if g.get("route") else g["space"])
        node(i, "okeanos" if i == "okeanos" else "guide", state=state, machine=g.get("machine"), address=g["target"],
             space=sp or None, name=g.get("space_name"))
        if sp:
            node(f"space:{sp}", "space", name=g.get("space_name"), machine=g.get("machine"))
            edge(i, "in-space", f"space:{sp}")
            if g.get("stream"):
                node(f"stream:{g['stream']}", "stream", machine=g.get("machine"))
                edge(f"space:{sp}", "in-stream", f"stream:{g['stream']}")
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
    """Put the derived loop: a loop node it no longer holds stays, as state gone; a loop edge it no longer derives goes.
    Returns how many records changed."""
    g.load()
    have = {n["id"] for n in derived["nodes"]}
    gone = [{**n, "state": "gone"} for n in g.nodes.values()
            if n["scope"] == LOOP and n["id"] not in have and n.get("state") != "gone"]
    keep = {_ekey(e) for e in derived["edges"]}
    loop = {i for i, n in g.nodes.items() if n["scope"] == LOOP}
    stale = [{**_edge(e), "gone": True} for k, e in g.edges.items()
             if e["type"] in LOOP_EDGES and k not in keep and e["from"] in loop and e["to"] in loop]
    return g.write(derived["nodes"] + gone, derived["edges"] + stale)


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
    for k in ("id", "scope", "kind", "state", "text", "limit", "edge", "since"):
        if getattr(args, k, None) is not None:
            req[k] = getattr(args, k)
    if args.settled:
        req["settled"] = args.settled == "yes"
    a = answer(g, req)
    print(json.dumps(a))
    return 1 if "error" in a else 0
