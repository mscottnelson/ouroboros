"""5.5 Model routing: per task kind, the ledger's harness, model and effort ranked by outcomes. A kind with fewer than
MIN_TASKS done tasks on a known harness keeps its priors (Settings' and the archetype's pick); past that, a task's
first start takes the top route, and SHARE of them try the next. The Router's dream (dreams.route) keeps the ranking
as routing.json's weights, policy that pick() follows over the ledger while it parses."""
import hashlib
import json
import math
import os
import re

from . import analytics
from .settings import AGENTS

MIN_TASKS = 5
WORDS = {"model": re.compile(r"[\w.:\[\]-]{1,80}"), "effort": re.compile(r"\w{1,20}")}   # as launch.py's REVIEWERS
SHARE = 0.1


def rows():
    """The ledger from this machine's record alone: its own outcomes (sent back, review rounds, reopened), no repo or
    session log read, so a start stays quick. Never raises."""
    try:
        return analytics.ledger([], analytics.events(analytics.KEEP_DAYS))
    except Exception:
        return []


def path():
    """routing.json, beside the person's archetypes folder."""
    from .archetypes import own_dir
    return os.path.join(os.path.dirname(own_dir().rstrip("/")), "routing.json")


def parse(text):
    """routing.json's weights -> {kind: its routes with a weight above 0, best first}. ValueError, saying why, unless
    every kind keeps a fallback: a route on a known harness with a weight above 0."""
    d = json.loads(text)
    kinds = d.get("kinds") if isinstance(d, dict) else None
    if not isinstance(kinds, dict):
        raise ValueError("it has no kinds map")
    ok = lambda r: isinstance(r, dict) and isinstance(r.get("harness"), str) and r["harness"] in AGENTS and \
        isinstance(r.get("weight"), (int, float)) and not isinstance(r["weight"], bool) and 0 <= r["weight"] <= 1 and \
        all(r.get(k) is None or isinstance(r[k], str) and w.fullmatch(r[k]) for k, w in WORDS.items())
    out = {}
    for k, rs in kinds.items():
        if not isinstance(rs, list) or not all(map(ok, rs)):
            raise ValueError(f"{k}'s routes aren't each a known harness with a weight from 0 to 1")
        out[k] = sorted((r for r in rs if r["weight"] > 0), key=lambda r: -r["weight"])
        if not out[k]:
            raise ValueError(f"{k} keeps no route with a weight above 0")
    return out


def weighted(kind):
    """The kind's routes from routing.json, or None (no file, a broken one, or the kind not in it)."""
    try:
        with open(path(), encoding="utf-8") as f:
            return parse(f.read()).get(kind)
    except Exception:   # a start never fails on it: the ledger's ranking stands
        return None


def kind(task):
    return task.get("kind") or task.get("archetype")  # as analytics.ledger names it


def _good(r):
    return not (r["sent_back"] or r["reopened"] or r["follow_up_fix"] is True or r["reverted"] is True
                or r["thumbs_down"] > r["thumbs_up"])


def ranked(rows, kind):
    """The kind's routes, best first: the lower bound of their share of good tasks (one lucky task never outranks a
    long record), then fewer tokens a task. [] below MIN_TASKS."""
    mine = [r for r in rows if r.get("kind") == kind and r.get("harness") in AGENTS]  # never a custom argv's binary
    if len(mine) < MIN_TASKS:
        return []
    groups = {}
    for r in mine:
        groups.setdefault((r["harness"], r["model"], r["effort"]), []).append(r)
    out = []
    for (h, m, e), rs in groups.items():
        tokens = [r["tokens_in"] + (r["tokens_out"] or 0) for r in rs if r["tokens_in"] is not None]
        out.append({"harness": h, "model": m, "effort": e, "tasks": len(rs),
                    "score": score(rs),
                    "tokens": sum(tokens) / len(tokens) if tokens else float("inf")})
    return sorted(out, key=lambda x: (-x["score"], x["tokens"], -x["tasks"]))


def score(rs):
    """The lower bound of the rows' share of good tasks."""
    return _wilson(sum(map(_good, rs)), len(rs))


def bounds(rs):
    """(lower, upper) of the rows' share of good tasks."""
    good = sum(map(_good, rs))
    return _wilson(good, len(rs)), 1 - _wilson(len(rs) - good, len(rs))


def draw(key):
    """A number in [0, 1) the same key always draws."""
    return int(hashlib.sha256(str(key).encode()).hexdigest()[:8], 16) / 0x100000000


def _wilson(good, n, z=1.96):
    p = good / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def pick(rows, kind, ref, usable=lambda harness: True):
    """The route task `ref` of `kind` starts on, or None (its priors). The same task always draws the same."""
    routes = [r for r in weighted(kind) or ranked(rows, kind) if usable(r["harness"])]
    if not routes:
        return None
    return dict(routes[1], which="next") if len(routes) > 1 and draw(ref) < SHARE else dict(routes[0], which="top")
