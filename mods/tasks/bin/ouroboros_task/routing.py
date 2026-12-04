"""5.5 Model routing: per task kind, the ledger's harness, model and effort ranked by outcomes. A kind with fewer than
MIN_TASKS done tasks on a known harness keeps its priors (Settings' and the archetype's pick); past that, a task's
first start takes the top route, and SHARE of them try the next."""
import hashlib
import math

from . import analytics
from .settings import AGENTS

MIN_TASKS = 5
SHARE = 0.1


def rows():
    """The ledger from this machine's record alone: its own outcomes (sent back, review rounds, reopened), no repo or
    session log read, so a start stays quick. Never raises."""
    try:
        return analytics.ledger([], analytics.events(analytics.KEEP_DAYS))
    except Exception:
        return []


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
                    "score": _wilson(sum(map(_good, rs)), len(rs)),
                    "tokens": sum(tokens) / len(tokens) if tokens else float("inf")})
    return sorted(out, key=lambda x: (-x["score"], x["tokens"], -x["tasks"]))


def _wilson(good, n, z=1.96):
    p = good / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def pick(rows, kind, ref, usable=lambda harness: True):
    """The route task `ref` of `kind` starts on, or None (its priors). The same task always draws the same."""
    routes = [r for r in ranked(rows, kind) if usable(r["harness"])]
    if not routes:
        return None
    draw = int(hashlib.sha256(str(ref).encode()).hexdigest()[:8], 16) / 0x100000000
    return dict(routes[1], which="next") if len(routes) > 1 and draw < SHARE else dict(routes[0], which="top")
