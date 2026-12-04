"""A worker's review round: `verify` starts its reviewers and verifier; one that never started, froze or failed
(#1439, #1450) is reported to its worker at once, with what to do next, and never counts as a round."""

import json
import os
import platform
import re
import shlex
import shutil

from .base import Fail, git, hc_json, now, own_core_check, run, STORE
from .agents import error_words, parent_of, status_word
from .output import say
from .settings import CLAUDE_PROFILE, review_limits, reviewer_command, settings_for, task_settings, TEMPLATES
from .store import open_store

STATE = os.path.join(STORE, ".reviewers.json")
# Nothing at all on its screen this long after it began: it never started (a macOS permission prompt for codex after an
# OS update holds even `codex --version`, out of sight).
BLANK_MS = 90 * 1000
# Its screen the same, timers and spinners aside, this long while still on its first turn: it froze (Codex "Working"
# at 0% context for 30 minutes, #1439). A reviewer at work reads files, so its screen moves.
FROZEN_MS = 5 * 60 * 1000


def screen_text(address):
    """Its screen and a little history as plain text; None when it can't be read."""
    r = run(["hc", "read", address, "--lines", "40", "--json"])
    if r.returncode != 0:
        return None
    try:
        return str(json.loads(r.stdout).get("text") or "")
    except (ValueError, AttributeError):
        return None


def still(text):
    """What of a screen counts as change: its words, without numbers (timers, token counts) or symbols (spinners)."""
    return " ".join(re.sub(r"[^A-Za-z]+", " ", text).split())


def last_line(text):
    lines = [" ".join(x.split()) for x in text.splitlines() if re.search(r"[A-Za-z]", x)]
    return lines[-1][:120] if lines else ""


def _load():
    try:
        with open(STATE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(STORE, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, STATE)


def verdict(k, seen, at, text):
    """Why reviewer k (its hc get) failed, or None while it looks fine. seen: what this pass kept of it ({since,
    screen}), updated in place. at: now (ms). text: its screen (None: unreadable)."""
    if status_word(k) == "error":
        return "error", error_words([k])
    if (k.get("turn") or 0) > 0 or text is None:
        return None
    born = k.get("created_ms") or seen.setdefault("born", at)
    if not text.strip():
        return ("blank", None) if at - born >= BLANK_MS else None
    words = still(text)
    if seen.get("screen") != words:
        seen["screen"], seen["since"] = words, at
        return None
    return ("frozen", last_line(text)) if at - seen.get("since", at) >= FROZEN_MS else None


def other_cli(k):
    """The other reviewer CLI's command, as a brief's Reviewer line gives it, when that CLI is here; else None."""
    who = (k.get("labels") or {}).get("ouroboros.agent") or ("codex" if "codex" in str(k.get("agent") or "") else "claude")
    other = "claude" if who == "codex" else "codex"
    if not shutil.which(other):
        return None, who
    return reviewer_command(other, folder=k.get("cwd")), who


def message(k, why, words, ended):
    """What its worker hears: why, that it is no round, and what to do next."""
    name = k.get("name") or k["address"]
    if why == "error":
        head = f'Herdr: your reviewer {name} ended in an error before its findings ("{words}").'
    elif why == "blank":
        head = f"Herdr: your reviewer {name} never started: nothing showed on its screen {BLANK_MS // 1000} s after it began."
    else:
        head = (f"Herdr: your reviewer {name} froze before its first answer: its screen hasn't changed in "
                f"{FROZEN_MS // 60000} minutes" + (f' (its last line: "{words}").' if words else "."))
    cmd, who = other_cli(k)
    parts = [head, "It is no review round: don't record it with reviewed."]
    parts.append("I ended it." if ended else f"Read what it said (`hc read {name}`), then end it (`hc kill {name}`).")
    if why == "error":
        parts.append("Start it once more with a smaller prompt (only the diff and what it needs)")
    else:
        parts.append("Start it once more")
    parts[-1] += (f"; if it fails again, review with the other CLI instead, its command `{cmd}`." if cmd else ".")
    if why != "error" and who == "codex" and platform.system() == "Darwin":
        parts.append("On a Mac this is often a system permission prompt for codex after a macOS update, out of sight "
                     "(even `codex --version` hangs): ask the person to look for it on the Mac's screen and allow it.")
    parts.append("If no reviewer can run, ask the person with your question tool, saying what failed.")
    return " ".join(parts)


def reviewer_pass(report, read=screen_text):
    """Every live reviewer here, each tick: one that ended in an error, showed nothing or froze on its first turn
    is ended (unless it already stopped) and its worker is told once, with why and what next."""
    d = hc_json("ls", "--label", "ouroboros.role=reviewer") or {}
    live = [k for k in d.get("terminals") or [] if k.get("state") == "live" and "/" not in str(k.get("address"))]
    state = _load()
    if not live and not state:
        return
    keep, at = {}, now()
    for row in live:
        k = hc_json("get", row["address"]) or row
        seen = keep[row["address"]] = dict(state.get(row["address"]) or {})
        if seen.get("told"):
            continue
        v = verdict(k, seen, at, read(row["address"]))
        if not v:
            continue
        why, words = v
        ended = False
        if why != "error":
            from .tick import quiet_hc
            ended = quiet_hc("kill", k).returncode == 0
        parent = parent_of(k)
        if parent:
            from .news import send_or_hold
            send_or_hold(parent, message(k, why, words, ended))
        seen["told"] = why
        report.setdefault("reviewers", []).append({"reviewer": k.get("name") or row["address"], "why": why,
                                                   "task": (k.get("labels") or {}).get("ouroboros.task"), "ended": ended})
    if keep != state:
        _save(keep)


def argv_of(cmd):
    """A Reviewer line's command as the worker's shell would split it: its PATH and Claude profile filled in."""
    prof = os.environ.get("CLAUDE_CONFIG_DIR")
    cmd = cmd.replace(CLAUDE_PROFILE, f"CLAUDE_CONFIG_DIR={shlex.quote(prof)} " if prof else "")
    return [w.replace("$PATH", os.environ.get("PATH", "")) for w in shlex.split(cmd)]


PASSED = ("pass", "report")  # report: a round recorded before reviewed took pass or fail
# review.adversary's default: on for a change to auth, secrets, sandboxing or what a hook may run, judged by its paths.
RISKY = re.compile(r"auth|secret|credential|token|password|keychain|sandbox|permission|guard|hook", re.I)


def adversary_on(s, t, where, head):
    """review.adversary: the task's --set, else Settings' tasks.adversary (on, off, auto), auto judged by the paths
    the change up to head touches against its base."""
    want = (t.get("set") or {}).get("adversary") or str(settings_for(s, t.get("space"))["tasks"].get("adversary") or "auto")
    if want in ("on", "off"):
        return want == "on"
    ok, out, _ = git(where, "diff", "--name-only", f"{t.get('base')}...{head}") if where and head and t.get("base") else (False, "", "")
    return bool(ok and RISKY.search(out))


def adversary_next(s, t, where, head):
    """The next round on head is the adversary's: the last one passed on head (or on a commit head only merges the
    base onto), wasn't the adversary's, and review.adversary is on."""
    from .commands import carried_over, rounds_this_run
    last = (rounds_this_run(t) or [{}])[-1]
    if last.get("result") not in PASSED or last.get("by_role") == "adversary" or not adversary_on(s, t, where, head):
        return False
    return last.get("head") == head or bool(where and head and last.get("head")
                                            and carried_over(s, t, where, {last["head"]}, head))


def cmd_verify(args):
    """L2: one review round's helpers, started together as the worker's hc children: one reviewer per Reviewer line
    and a verifier (the first line's CLI) that runs the repo's real gates; L3: after a round passed on this commit,
    the adversary alone when review.adversary is on. Says how to wait, read and record it."""
    from . import archetypes, templates
    from .commands import rounds_this_run, rounds_used, work_tree
    own_core_check()
    with open_store(args, write=False) as s:
        t = s.find(args.id)
        on, rounds = review_limits(s, t)
        if not on:
            raise Fail(f"Review is off for {s.name(t)}: there is no round to start.")
        if rounds_used(t) >= rounds:
            raise Fail(f"All {rounds} review rounds of {s.name(t)} are used: fix what the last round found at or above Must "
                       "fix, commit and say ready, writing in its details that the last fix wasn't reviewed again. Never "
                       "ask for another round: only the person adds one.")
        where, ref = work_tree(s, t, getattr(args, "folder", None))
        if not where:
            raise Fail(f"{s.name(t)} isn't in a git repo: there is no diff to review.")
        if ref == "HEAD" and git(where, "status", "--porcelain", "--untracked-files=no")[1]:
            raise Fail(f"{where} has uncommitted changes: a round reviews a commit. Commit first.")
        if args.since and not git(where, "rev-parse", "--verify", "--quiet", f"{args.since}^{{commit}}")[0]:
            raise Fail(f"--since {args.since} isn't a commit in {where}.")
        start = args.since or t.get("base")
        if not start:
            raise Fail(f"{s.name(t)} has no base branch: name the commit to review from with --since.")
        lines = task_settings(s, t, live=True)
        key, low = s.key(t), s.ref(t).lower()
        head = git(where, "rev-parse", ref)[1]
        attack = adversary_next(s, t, where, head)
        last = (rounds_this_run(t) or [{}])[-1]
        if not attack and last.get("result") in PASSED and last.get("head") == head:
            raise Fail(f"A round passed on {head[:7]}" + (", the adversary's too" if last.get("by_role") == "adversary" else "")
                       + ": the review is done. Say ready.")
    if attack:
        args.since, start = None, t.get("base") or start
    rng = f"{start}..{ref}" if args.since else f"{start}...{ref}"
    must = next((x["value"] for x in lines if x["label"] == "Must fix"), "major")
    goal = ((t.get("prompt") or "").strip() or t["title"]) + (f"\nExit test: {t['exit']}" if t.get("exit") else "")
    later = " A later round: check that the last round's findings are fixed; code a round passed isn't reviewed again." \
        if args.since else ""
    common = f"The task, {s.name(t)}, in {where}:\n{goal}\n\nThe diff: `git -C {where} diff {rng}`."
    templates.instructions("reviewer")
    review = (f"You review a change. Read {os.path.join(TEMPLATES, 'reviewer.md')} first.\n\n{common}{later}\n\nMust fix: "
              f"{must} and up. Give your findings as your last message, must-fix apart from follow-up.")
    try:
        verifier = archetypes._write("verifier", archetypes.compose("verifier")["text"])
    except OSError as e:
        raise Fail(f"Can't write the verifier's instructions ({e}): start verify outside a read-only sandbox.")
    check = (f"You verify a change. Read {verifier} first.\n\n{common}\n\nGive each gate's command and raw result as your "
             "last message: a failure is a must-fix finding; a gate your read-only sandbox refused is \"couldn't run here\", "
             "never a finding.")
    revs = [x["value"] for x in lines if x["label"].startswith("Reviewer") and isinstance(x.get("value"), dict)
            and x["value"].get("command")]
    if not revs:
        raise Fail(f"{s.name(t)} has no reviewer that can run here: its Settings block's Reviewer line says why.")
    if attack:
        try:
            adv = archetypes._write("adversary", archetypes.compose("adversary")["text"])
        except OSError as e:
            raise Fail(f"Can't write the adversary's instructions ({e}): start verify outside a read-only sandbox.")
        jobs = [(f"{low}-review-adversary", revs[0], f"You attack a change. Read {adv} first.\n\n{common}\n\nGive your "
                 "findings as your last message, each with its level and proof, must-fix apart from follow-up.")]
    else:
        jobs = [(f"{low}-review" + (f"-{i + 1}" if i else ""), r, review) for i, r in enumerate(revs)]
        jobs.append((f"{low}-review-verify", revs[0], check))
    started = []
    for name, r, prompt in jobs:
        res = run(["hc", "run", "--bg", "--name", name, "--label", f"ouroboros.task={key}", "--label", "ouroboros.role=reviewer",
                   "--label", f"ouroboros.agent={r['agent']}", "--cwd", where, "--", *argv_of(r["command"]), prompt])
        if res.returncode != 0:
            raise Fail(f"{name} didn't start ({(res.stderr or res.stdout).strip()}); "
                       + (f"{', '.join(started)} did: end them with `hc kill <name>` before you try again." if started else "try again."))
        started.append(name)
    left = rounds - rounds_used(t)
    say(args, {"started": started, "head": head, "range": rng, "rounds_left": left},
        f"Started {', '.join(started)} on {head[:7]}. Wait for each with `hc wait <name> --timeout 600` (again on a timeout, "
        "or when it returns at turn 0 while `hc read <name>` shows it working; on a startup screen, ask the person to "
        "answer it in its terminal), read it with `hc read <name> --lines 400`, then `hc kill <name>`. One that errors or "
        f"never reports makes this no round. Fix what any finds at or above Must fix ({must}) and commit; record the round "
        f"once with `ouroboros-task reviewed --commit {head[:12]} --pass|--fail --report \"<findings, a line>\"` (--pass: "
        "nothing at or above Must fix; ready takes only a passed commit). Run yourself any gate the verifier couldn't run "
        "here. Findings below Must fix, or ones you judge wrong, go in your summary with why, unfixed. After a pass, run "
        "verify again: it starts the adversary when this change gets one, else says ready. Otherwise, while rounds are left "
        f"({left} of {rounds} with this one), check your fixes with `ouroboros-task verify --since {head[:12]}`; once they "
        "are used, say ready, writing in its details that the last fix wasn't reviewed again. A clean merge of the base onto "
        "a reviewed commit needs no new round.")
