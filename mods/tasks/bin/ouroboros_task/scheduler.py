"""Keeps the scheduler (ouroboros-automations) running on this machine."""

import hashlib
import os
import sys

from .base import bundle, ENTRY, hc_json, HOME, run, SESSION
from .store import read_list, store_files


def script_hash():
    return hashlib.sha1(bundle()).hexdigest()


SCHEDULER = "ouroboros-automations"


def ensure_scheduler(quiet=False):
    """Keeps one scheduler on this machine while any folder has automations or tasks at work (it
    runs the queue and tells Guides their tasks' news), and always on the machine that serves the web app
    (its home round tells Okeanos every machine's news: home.main_here): herdr-core runs it (hc run --keep) as
    ouroboros-automations, in Ouroboros's own herdr-core session (base.SESSION) like everything it starts."""
    need = any((d := read_list(p) or {}).get("automations") or any(t.get("state") in ("scheduled", "queued", "running", "ready") for t in d.get("tasks") or [])
               for p in store_files())
    if not need:
        from .home import main_here
        need = main_here()
    k = hc_json("get", SCHEDULER)
    ok = bool(k and k.get("state") == "live" and "scheduler" in " ".join((k.get("foreground") or {}).get("argv") or k.get("argv") or []))
    if ok or not need:
        return {"running": ok, "started": False, "note": "The scheduler is running." if ok else "Nothing at work here: no scheduler needed."}
    if k:
        # Its program was lost (a restart left a shell): replace it.
        run(["hc", "kill", SCHEDULER])
        run(["hc", "rm", SCHEDULER])
    r = run(["hc", "run", "--bg", "--json", "--keep", "--no-parent", "--no-notify", "--name", SCHEDULER, "--cwd", HOME,
             "--", sys.executable, ENTRY, "scheduler"])
    started = r.returncode == 0
    return {"running": started, "started": started, "note": "Started the scheduler." if started else f"Couldn't start the scheduler: {r.stderr.strip()}"}


GRAPH_EVERY = 60
_synced = 0


def graph_pass(report):
    """The scheduler's own passes, at most once a minute: the dreams' cadence, main landing live (main_lands.py), then
    the knowledge graph."""
    global _synced
    import time
    if time.monotonic() - _synced < GRAPH_EVERY:
        return
    _synced = time.monotonic()
    try:
        dream_pass(report)
    except Exception as e:  # never stops the graph's pass
        report["dreams"] = {"error": str(e)}
    try:
        from .main_lands import main_pass
        main_pass(report)
    except Exception as e:  # never stops the graph's pass
        report["main_lands"] = {"error": str(e)}
    _graph(report)


def dream_pass(report, now_ms=None):
    """Starts each dreamer that is due (dreams.due), on the machine the Dreamers stream lives on (the serving one). A
    start that fails is tried again next round."""
    import time
    from . import dreams
    from .home import main_here
    if not main_here():
        return
    now = now_ms if now_ms is not None else int(time.time() * 1000)
    out = {}
    for d, why in dreams.due(now):
        try:
            dreams.start(d, why)
            dreams.started(d, now)
            out[d] = why
        except Exception as e:
            out[d] = f"failed: {e}"
    if out:
        report["dreams"] = out


def _graph(report):
    """Keeps the loop current in the knowledge graph (`graph sync`)."""
    from . import graph
    g = graph.client()
    try:
        report["graph"] = graph.sync(g, graph.live())
    finally:
        if isinstance(g, graph.Client):
            g.close()
