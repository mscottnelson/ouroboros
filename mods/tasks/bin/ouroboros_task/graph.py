"""The knowledge graph (docs/ouroboros.md, "The knowledge graph: a provider contract"): one JSON request, one JSON
answer, served by the default file store or a provider of the person's own (Client). The loop itself (Okeanos, streams,
spaces, Guides, tasks, agents, subagents) is modelled in it by derive() and kept current by sync(); everything later
reads and writes through it."""
import contextlib
import fcntl
import json
import os
import re
import select
import subprocess
import sys
import time
import urllib.parse

CONTRACT = "1"
OPS = ("hello", "put", "node", "nodes", "subtree", "open_questions", "decisions", "memory", "plan", "related", "compress",
       "graph", "changes")
LOOP_KINDS = {"okeanos", "stream", "space", "guide", "task", "agent", "subagent"}
KINDS = LOOP_KINDS | {"plan", "decision", "question", "memory", "evidence"}
EDGES = {"in-plan", "decides", "answers", "side-of", "after", "supersedes", "cites", "oversees", "in-stream", "in-space"}
LOOP_EDGES = {"oversees", "in-space", "in-stream", "after"}  # the edges sync derives, and retracts
LOOP = "loop"  # the scope the loop's own nodes live in
HOOK_WAIT = 0.3  # a hook's whole wait on a provider
SLOW = 10  # anything else's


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


def _refused(put):
    for n in put.get("nodes") or []:
        if not isinstance(n, dict) or not isinstance(n.get("id"), str) or n.get("kind") not in KINDS or not n.get("scope") or not isinstance(n["scope"], str):
            return {"error": f"a node needs an id, a kind ({', '.join(sorted(KINDS))}) and a scope: {n!r}"}
    for e in put.get("edges") or []:
        if not isinstance(e, dict) or e.get("type") not in EDGES or not all(isinstance(e.get(k), str) for k in ("from", "to")):
            return {"error": f"an edge needs from, to and a type ({', '.join(sorted(EDGES))}): {e!r}"}
    return None


def answer(g, req):
    """One request, one answer: {"error": ...} for a request the contract doesn't take."""
    op = req.get("op") if isinstance(req, dict) else None
    if op not in OPS:
        return {"error": f"unknown operation {op!r}"}
    if op == "hello":
        return {"contract": CONTRACT, "ops": list(OPS)}
    if op == "put":
        return _refused(req) or {"changed": g.write(req.get("nodes") or [], req.get("edges") or [])}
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


# ---- a provider of the person's own (the settings file's `graph`) ----------------------------------------------------

def configured():
    """The settings file's `graph`: {command, args, env}, or None for the default store."""
    from .settings import read_settings
    p = read_settings().get("graph")
    return p if isinstance(p, dict) and isinstance(p.get("command"), str) and p["command"] else None


def provider_env(spec):
    """A plain environment plus what `env` names, each only as `"NAME": "${NAME}"` (as in the managed MCP set: a
    secret never sits in the settings file)."""
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR", "USER") if k in os.environ}
    for k, v in (spec.get("env") or {}).items():
        if v == "${%s}" % k and k in os.environ:
            env[k] = os.environ[k]
    return env


class Client:
    """The graph as the rest of Ouroboros asks it: the provider, started on first use and killed when it misses a
    deadline (a late answer would answer the next request). An operation its `hello` leaves out goes to the default
    store, which then also keeps every write. A write it doesn't take in time waits in `pending/`, one file each,
    and replays in order, under pending/.lock, before the next unhurried request; while any wait, a new write queues
    behind them, folded into the newest when no replay is running (a provider down for a day leaves one file)."""

    def __init__(self, spec, path):
        self.spec, self.local, self.proc, self.buf, self.ops = spec, Store(path), None, b"", None
        self.pending = os.path.join(path, "pending")

    def close(self):
        p, self.proc = self.proc, None
        if p:
            with contextlib.suppress(OSError):
                p.kill()
            p.wait()
            for f in (p.stdin, p.stdout):
                with contextlib.suppress(OSError):
                    f.close()

    def _call(self, req, deadline):
        try:
            if not self.proc:
                self.proc, self.buf = subprocess.Popen([self.spec["command"], *map(str, self.spec.get("args") or [])],
                                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
                                                       stderr=subprocess.DEVNULL, env=provider_env(self.spec)), b""
                os.set_blocking(self.proc.stdin.fileno(), False)
            data = (json.dumps(req) + "\n").encode()
            while data:  # a provider that stops reading holds no one past the deadline
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([], [self.proc.stdin], [], left)[1]:
                    raise TimeoutError
                with contextlib.suppress(BlockingIOError):
                    data = data[os.write(self.proc.stdin.fileno(), data):]
            while b"\n" not in self.buf:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([self.proc.stdout], [], [], left)[0]:
                    raise TimeoutError
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                if not chunk:
                    raise EOFError
                self.buf += chunk
            line, self.buf = self.buf.split(b"\n", 1)
            a = json.loads(line)
            return a if isinstance(a, dict) else None
        except (OSError, ValueError, TimeoutError, EOFError):
            self.close()
            return None

    def _hello(self, deadline):
        if self.ops is None:
            h = self._call({"op": "hello"}, deadline)
            if h and h.get("contract") == CONTRACT and isinstance(h.get("ops"), list):
                self.ops = set(h["ops"])
        return self.ops

    def _deliver(self, put, deadline):
        """False while the provider doesn't answer; a write it refuses is answered, and goes (a replay won't help)."""
        ops = self._hello(deadline)
        a = self._call(put, deadline) if ops else None
        if a is None:
            return False
        if "error" not in a and set(OPS) - ops:
            self.local.write(put.get("nodes") or [], put.get("edges") or [])
        return True

    def _queued(self):
        return sorted(f for f in os.listdir(self.pending) if f.endswith(".json")) if os.path.isdir(self.pending) else []

    @contextlib.contextmanager
    def _lock(self):
        """Yields whether this process now holds pending/.lock (False: another is replaying)."""
        os.makedirs(self.pending, exist_ok=True)
        with open(os.path.join(self.pending, ".lock"), "a") as lk:
            try:
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                yield False
                return
            yield True

    def _queue(self, put, held=False):
        """Queue a write: folded into the newest queued one when no replay can be reading it, else a file of its own."""
        with (contextlib.nullcontext(True) if held else self._lock()) as mine:
            q = self._queued()
            if mine and q:
                p = os.path.join(self.pending, q[-1])
                with open(p) as fh:
                    put = _fold(json.load(fh), put)
            else:
                p = os.path.join(self.pending, f"{time.time_ns():020d}-{os.getpid()}.json")
            tmp = os.path.join(self.pending, f".{os.getpid()}.tmp")
            with open(tmp, "w") as fh:
                json.dump(put, fh)
            os.replace(tmp, p)
        return {"queued": len(self._queued())}

    def _drain(self, deadline):
        """Deliver what waits, oldest first, until none does (one queued meanwhile too); False if any still waits.
        Call with the lock held."""
        while q := self._queued():
            p = os.path.join(self.pending, q[0])
            with open(p) as fh:
                put = json.load(fh)
            if not self._deliver(put, deadline):
                return False
            os.unlink(p)
        return True

    def ask(self, req, wait=None):
        """One request's answer, or None when the provider didn't answer within `wait` seconds (a hook's HOOK_WAIT;
        unhurried, SLOW). A write it didn't take answers {"queued": n}."""
        deadline = time.monotonic() + (SLOW if wait is None else wait)
        op = req.get("op") if isinstance(req, dict) else None
        if op == "put":
            if _refused(req):
                return _refused(req)
            if wait is not None and self._queued():
                return self._queue(req)
            with self._lock() as mine:
                if not mine:
                    return self._queue(req)
                if not self._drain(deadline):
                    return self._queue(req, held=True)
                ops = self._hello(deadline)
                a = self._call(req, deadline) if ops else None
                if a is None:
                    return self._queue(req, held=True)
                if "error" not in a and set(OPS) - ops:
                    self.local.write(req.get("nodes") or [], req.get("edges") or [])
                return a
        if wait is None and self._queued():
            with self._lock() as mine:
                if mine:
                    self._drain(deadline)
        ops = self._hello(deadline)
        if ops is None:
            return None
        if op not in ops:
            return answer(self.local, req)
        return self._call(req, deadline)


def _fold(old, new):
    """Two writes as one, the newer winning by id (nodes) and by from, type and to (edges)."""
    nodes = {n["id"]: n for n in (old.get("nodes") or []) + (new.get("nodes") or [])}
    edges = {_ekey(e): e for e in (old.get("edges") or []) + (new.get("edges") or [])}
    return {"op": "put", "nodes": list(nodes.values()), "edges": list(edges.values())}


def client():
    """The configured provider's Client, or the default store."""
    spec = configured()
    return Client(spec, root()) if spec else Store(root())


def ask(g, req, wait=None):
    return g.ask(req, wait) if isinstance(g, Client) else answer(g, req)


# ---- graph check: the contract's tests against a provider ------------------------------------------------------------

_C = "graph-check"
CHECK_NODES = [
    {"id": "check:plan", "kind": "plan", "scope": _C, "title": "Ship checkout"},
    {"id": "check:q1", "kind": "question", "scope": _C, "state": "open", "text": "Which payment provider?"},
    {"id": "check:q2", "kind": "question", "scope": _C, "state": "answered", "text": "Dark mode?"},
    {"id": "check:d1", "kind": "decision", "scope": _C, "by": "me", "state": "settled", "why": "cheaper"},
    {"id": "check:d2", "kind": "decision", "scope": _C, "by": "self", "state": "open", "why": "reversible"},
    {"id": "check:m1", "kind": "memory", "scope": _C, "text": "Run the checkout tests with the sandbox key"},
    {"id": "check:m2", "kind": "memory", "scope": _C, "text": "The logo is blue", "pinned": True},
    {"id": "check:m3", "kind": "memory", "scope": _C, "text": "The logo is blue", "pinned": True},
    {"id": "check:m4", "kind": "memory", "scope": _C, "text": "Old checkout note"},
    {"id": "check:t1", "kind": "task", "scope": _C, "state": "running"},
    {"id": "check:t2", "kind": "task", "scope": _C, "state": "todo"},
    {"id": "check:a1", "kind": "agent", "scope": _C, "state": "working"},
]
CHECK_EDGES = [
    {"from": "check:t1", "type": "in-plan", "to": "check:plan"}, {"from": "check:t2", "type": "in-plan", "to": "check:plan"},
    {"from": "check:t2", "type": "after", "to": "check:t1"}, {"from": "check:d1", "type": "answers", "to": "check:q2"},
    {"from": "check:m1", "type": "supersedes", "to": "check:m4"}, {"from": "check:t1", "type": "oversees", "to": "check:a1"},
]
CHECK_ASKS = [
    {"op": "node", "id": "check:q1"}, {"op": "node", "id": "check:none"},
    {"op": "nodes", "scope": _C}, {"op": "nodes", "scope": _C, "kind": "task"}, {"op": "nodes", "scope": _C, "state": "running"},
    {"op": "subtree", "id": "check:t1"}, {"op": "open_questions", "scope": _C},
    {"op": "decisions", "scope": _C}, {"op": "decisions", "scope": _C, "settled": True},
    {"op": "decisions", "scope": _C, "settled": False},
    {"op": "memory", "scope": _C, "text": "how do I run checkout tests?", "limit": 2},
    {"op": "memory", "scope": _C, "text": "unrelated words", "limit": 5},
    {"op": "plan", "id": "check:plan"}, {"op": "related", "id": "check:t1"}, {"op": "related", "id": "check:t1", "edge": "after"},
    {"op": "compress", "scope": _C},
]


def _same(a):
    """An answer with its lists in one order, so two stores' answers compare."""
    if isinstance(a, dict):
        return {k: _same(v) for k, v in a.items()}
    if isinstance(a, list):
        return sorted((_same(x) for x in a), key=lambda x: json.dumps(x, sort_keys=True))
    return a


def check(g):
    """What a provider gets wrong against the contract: its answers to the fixture, written in scope graph-check,
    against the default store's. Empty when it keeps the contract."""
    import tempfile
    h = g._hello(time.monotonic() + SLOW)
    if not h:
        return ["hello: no answer, or not contract " + CONTRACT]
    out = [f"hello: lists {op}, which the contract hasn't" for op in sorted(h - set(OPS))]
    out += [f"hello: leaves out {op}, which a provider must serve" for op in ("hello", "put") if op not in h]
    if out:
        return out
    with tempfile.TemporaryDirectory() as d:
        ref = Store(d)
        put = {"op": "put", "nodes": CHECK_NODES, "edges": CHECK_EDGES}
        answer(ref, put)
        for what, a in (("put", g.ask(put)), ("put again", g.ask(put))):
            if a is None or "error" in a or "queued" in a:
                out.append(f"{what}: {a!r}")
        bad = g._call({"op": "put", "nodes": [{"id": "check:x", "kind": "nonsense", "scope": _C}]}, time.monotonic() + SLOW)
        if not (bad and "error" in bad):
            out.append(f"put: took a node of no kind the contract has: {bad!r}")
        gone = {"op": "put", "edges": [{**CHECK_EDGES[-1], "gone": True}]}
        for req in CHECK_ASKS + [gone, {"op": "subtree", "id": "check:t1"}]:  # the last: a retracted edge stays gone
            if req is gone:
                g.ask(gone)
                answer(ref, gone)
                continue
            if req["op"] not in h:
                continue
            got, want = g._call(req, time.monotonic() + SLOW), answer(ref, req)
            if _same(got) != _same(want):
                out.append(f"{req['op']} {json.dumps({k: v for k, v in req.items() if k != 'op'})}: answered "
                           f"{json.dumps(got)[:200]}, the contract's answer is {json.dumps(want)[:200]}")
    return out


# ---- the loop's own nodes -----------------------------------------------------------------------------------------

def derive(lists, guides, terms, machine, streams=(), context=None):
    """The loop as nodes and edges: from task lists (store.read_list's), Guides (machines.directory's rows), this
    machine's terminals (hc ls) and the sidebar's streams (streams.streams()). Ids: okeanos, stream:<id>, space:<id>,
    guide:<target>, task:<KEY>, agent:<machine>/<address>. A task's `needs` says what the news pass last saw: it waits on
    the person. context: {address: context.shape()}, put on a live agent's own node."""
    term = {t["address"]: t for t in terms}
    ctx = lambda ad: (context or {}).get(ad) if ad in term else None
    nodes, edges = {}, []

    def node(id, kind, **f):
        nodes[id] = {"id": id, "kind": kind, "scope": LOOP, **{k: v for k, v in f.items() if v is not None}}

    def edge(a, t, b):
        if {"from": a, "type": t, "to": b} not in edges:
            edges.append({"from": a, "type": t, "to": b})

    from .settings import bare
    filed = {bare(x): st for st in streams for x in st.get("spaces") or []}  # space ids are random: the bare id is enough
    gid, by_space = {}, {}
    for g in guides:
        local = not g.get("route")
        t = term.get(g["address"])
        state = ((t.get("status") or "live") if t else "gone") if local else "live"
        i = "okeanos" if g.get("role") == "everything" else f"guide:{g['target']}"
        # a space id is its machine's own: one reached over a link carries the route, as the web app's place id does
        sp = g.get("space") and (f"{g['route']}/{g['space']}" if g.get("route") else g["space"])
        st = filed.get(bare(g.get("space") or "")) if i != "okeanos" else None
        sid = st["id"] if st else g.get("stream")   # filed by its space in the sidebar, else its own label's
        node(i, "okeanos" if i == "okeanos" else "guide", state=state, machine=g.get("machine"), address=g["target"],
             space=sp or None, name=g.get("dreamer") or g.get("space_name"), stream=sid,
             stream_name=(st.get("name") or st["id"]) if st else sid, context=ctx(g["address"]) if local else None)
        if sp:
            node(f"space:{sp}", "space", name=g.get("space_name"), machine=g.get("machine"))
            edge(i, "in-space", f"space:{sp}")
            if sid:
                node(f"stream:{sid}", "stream", name=st and st.get("name"), machine=g.get("machine"))
                edge(f"space:{sp}", "in-stream", f"stream:{sid}")
        elif sid:   # a stream's own Guide (its lead, a dreamer): in no space
            node(f"stream:{sid}", "stream", name=st and st.get("name"), machine=g.get("machine"))
            edge(i, "in-stream", f"stream:{sid}")
        if sid and i != "okeanos":  # a stream's subtree: its Guides and theirs (Okeanos oversees the stream)
            edge(f"stream:{sid}", "oversees", i)
        if local:
            gid[g["address"]] = i
            by_space.setdefault(g.get("space"), i)
    if "okeanos" in nodes:
        for i in nodes:
            if nodes[i]["kind"] in ("guide", "stream"):
                edge("okeanos", "oversees", i)

    agent = {}
    for lst in lists:
        prefix = lst.get("prefix") or "T"
        for t in lst.get("tasks") or []:
            key = f"task:{prefix}-{t['id']}"
            waits = t.get("state") in ("running", "ready") and any(t.get(f) for f in ("waits", "trust_ask", "held_ask", "attention"))
            node(key, "task", title=t.get("title"), state=t.get("state"), machine=machine, space=t.get("space"), needs=waits or None)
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
                     address=ad, harness=a[0].get("agent"), context=ctx(ad))
                edge(key, "oversees", aid)
                if live and t.get("state") not in ("done", "archived"):
                    agent[ad] = aid
            if t.get("side_of") is not None:  # a task's subtree holds its side tasks
                edge(f"task:{prefix}-{t['side_of']}", "oversees", key)
            for d in t.get("after") or []:
                edge(key, "after", f"task:{prefix}-{d}" if isinstance(d, int) or str(d).isdigit() else f"task:{d}")

    grew = True
    while grew:  # subagents: terminals started by an agent, or by one of its subagents
        grew = False
        for ad, t in term.items():
            if ad not in agent and ad not in gid and t.get("parent") in agent:
                aid = f"agent:{machine}/{ad}"
                node(aid, "subagent", state=t.get("status") or "live", machine=machine, address=ad, name=t.get("name"),
                     context=ctx(ad))
                edge(agent[t["parent"]], "oversees", aid)
                agent[ad], grew = aid, True
    return {"nodes": list(nodes.values()), "edges": edges}


def sync(g, derived):
    """Put the derived loop: a loop node it no longer holds stays, as state gone; a loop edge it no longer derives goes.
    Through a provider, the loop edges not yet retracted are kept in loop-edges.json, as the contract can't list edges.
    Returns how many records changed."""
    have = {n["id"] for n in derived["nodes"]}
    keep = {_ekey(e) for e in derived["edges"]}
    if isinstance(g, Client):
        a = g.ask({"op": "nodes", "scope": LOOP})
        if not a or "nodes" not in a:
            raise RuntimeError(f"the graph provider didn't answer: {a!r}" if a else "the graph provider didn't answer")
        old = a["nodes"]
        last = os.path.join(os.path.dirname(g.pending), "loop-edges.json")
        try:
            with open(last) as fh:
                before = [e for e in json.load(fh) if isinstance(e, dict)]
        except (OSError, ValueError):
            before = []
        loop = {n["id"] for n in old} | have
    else:
        g.load()
        old, before = list(g.nodes.values()), list(g.edges.values())
        loop = {i for i, n in g.nodes.items() if n["scope"] == LOOP}
    gone = [{**n, "state": "gone"} for n in old if n["scope"] == LOOP and n["id"] not in have and n.get("state") != "gone"]
    stale = [{**_edge(e), "gone": True} for e in before
             if e["type"] in LOOP_EDGES and _ekey(e) not in keep and e["from"] in loop and e["to"] in loop]
    if not isinstance(g, Client):
        return g.write(derived["nodes"] + gone, derived["edges"] + stale)
    a = g.ask({"op": "put", "nodes": derived["nodes"] + gone, "edges": derived["edges"] + stale}) or {}
    if "error" in a:
        raise RuntimeError(f"the graph provider refused the loop: {a['error']}")
    dropped = {_ekey(e) for e in stale}
    left = [_edge(e) for e in before if e["type"] in LOOP_EDGES and _ekey(e) not in keep and _ekey(e) not in dropped]
    tmp = f"{last}.{os.getpid()}.tmp"
    os.makedirs(os.path.dirname(last), exist_ok=True)
    with open(tmp, "w") as fh:
        json.dump(derived["edges"] + left, fh)
    os.replace(tmp, last)
    return a.get("changed", 0)


def live():
    """derive() over this machine as it is now."""
    from . import base, context, machines, store
    lists = [d for d in (store.read_list(p) for p in store.store_files()) if store.is_task_list(d)]
    try:
        _, guides = machines.directory(max_age=machines.REACH_EVERY_MS * 2)  # the cached map: never a probe
    except Exception:  # an unreachable link still leaves this machine's own loop
        guides = []
    terms = [t for t in ((base.hc_json("ls") or {}).get("terminals") or []) if "/" not in t["address"]]
    here = next((g.get("machine") for g in guides if not g.get("route") and g.get("machine")), None)
    try:
        from .streams import streams
        filed = streams()
    except Exception:  # an unreadable sidebar leaves the loop without streams
        filed = []
    return derive(lists, guides, terms, here or __import__("socket").gethostname().split(".")[0], filed, context.load())


def cmd_graph(args):
    if args.op == "serve":  # the default store, as a provider
        serve(Store(root()), sys.stdin, sys.stdout)
        return 0
    g = client()
    try:
        if args.op == "check":
            if not isinstance(g, Client):
                print(json.dumps({"error": "no provider in the settings file's graph: the default keeps the contract"}))
                return 1
            bad = check(g)
            print(json.dumps({"ok": not bad, "failures": bad}))
            return 1 if bad else 0
        if args.op == "sync":
            try:
                print(json.dumps({"changed": sync(g, live())}))
            except RuntimeError as e:
                print(json.dumps({"error": str(e)}))
                return 1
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
        a = ask(g, req) or {"error": "the graph provider didn't answer"}
        print(json.dumps(a))
        return 1 if "error" in a else 0
    finally:
        if isinstance(g, Client):
            g.close()
