"""A Guide's soft agent budget (Michael, 2026-12-03): its space's running task agents weighed by model cost. One unit
is 20 Haiku, 7 Sonnet (medium), 3 Opus (medium to xhigh) or Sol (high), or 1 Fable or Astra (medium). Over it, add,
start and resume still work: they say how far over and which running tasks weigh most, so the Guide can queue.
Settings: agents.budget (units; 0 is off) and agents.weights ({family or "family:effort": units}), Everywhere's,
then the space's own (Settings › Agents; service/settings.ts)."""

import re

from .settings import argv_model, bare, read_settings
from .store import read_list, store_files

BUDGET = 1.0
WEIGHTS = {"haiku": 1 / 20, "sonnet": 1 / 7, "opus": 1 / 3, "sol": 1 / 3, "fable": 1.0, "astra": 1.0}
UNKNOWN = "opus"  # a model it can't tell (or the CLI's own default) weighs as Opus
NAMES = {"haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus", "sol": "Sol", "fable": "Fable", "astra": "Astra"}


def family(model):
    """"claude-opus-5-5", "opus[1m]", "gpt-6.2-sol" -> opus, opus, sol; None when no known family is in it."""
    words = set(re.split(r"[^a-z]+", str(model or "").lower()))
    return next((f for f in WEIGHTS if f in words), None)


def weight(model, effort, weights):
    fam = family(model) or UNKNOWN
    return weights.get(f"{fam}:{effort}", weights.get(fam, weights.get(UNKNOWN, WEIGHTS[UNKNOWN])))


def _units(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def budget_for(space, d=None):
    """(budget in units, weights) for a space: Ouroboros's, then Everywhere's, then the space's own."""
    d = read_settings() if d is None else d
    spaces = d.get("spaces") if isinstance(d.get("spaces"), dict) else {}
    budget, weights = BUDGET, dict(WEIGHTS)
    for layer in (d.get("everywhere"), spaces.get(bare(space)) if space else None):
        a = layer.get("agents") if isinstance(layer, dict) else None
        if not isinstance(a, dict):
            continue
        if _units(a.get("budget")) is not None:
            budget = a["budget"]
        if isinstance(a.get("weights"), dict):
            weights.update({k: v for k, v in a["weights"].items() if isinstance(k, str) and _units(v) is not None})
    return budget, weights


def task_model(t, argv=None):
    """(model, effort) a task's agent runs: its argv (the last agent's unless given), else its own picks."""
    if argv is None:
        argv = ((t.get("agents") or [{}])[-1] or {}).get("argv") or []
    model, effort = argv_model(list(argv))
    return model or t.get("model"), effort or t.get("effort")


def running(space, skip=None):
    """[(title, model, effort)] of the space's tasks whose agent runs, read from every task list on disk; `skip` is
    (folder, id) of one to leave out. Its worker's helpers aren't counted: telling them needs hc for each task."""
    out = []
    for path in store_files():
        d = read_list(path) or {}
        for t in d.get("tasks") or []:
            if t.get("state") != "running" or t.get("archived") or bare(t.get("space")) != bare(space):
                continue
            if skip == (d.get("folder"), t.get("id")) or not t.get("agents") or t["agents"][-1].get("ended"):
                continue
            out.append((t.get("title") or "", *task_model(t)))
    return out


def check(space, new, skip=None, d=None):
    """None when the space stays within its budget (or it is off), else {used, budget, over, heaviest} after adding
    `new` (model, effort) to what runs there now."""
    if not space:
        return None
    budget, weights = budget_for(space, d)
    if budget <= 0:
        return None
    rows = sorted(((weight(m, e, weights), title, m) for title, m, e in running(space, skip)), key=lambda x: -x[0])
    used = sum(w for w, _, _ in rows) + weight(*new, weights)
    if used <= budget + 1e-9:
        return None
    return {"used": round(used, 2), "budget": budget, "over": round(used - budget, 2),
            "heaviest": [{"title": title, "weight": round(w, 2), "model": m} for w, title, m in rows[:3]]}


def words(b, adding=False):
    """What a start (or, adding, a start now) over the budget says, without the task's own name."""
    heavy = ", ".join(f'"{h["title"]}" ({NAMES.get(family(h["model"]), (h["model"] or "default model") + ", as Opus")}, '
                      f'{h["weight"]:g})' for h in b["heaviest"])
    lead = "starting it now would take" if adding else "its start took"
    return (f"{lead} this space's running agents to {b['used']:g} of its {b['budget']:g}-unit agent budget "
            f"({b['over']:g} over)." + (f" Heaviest running: {heavy}." if heavy else "") +
            " A task that can wait can be queued --after one of them instead.")
