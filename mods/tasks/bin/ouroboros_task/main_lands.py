"""Main lands live: when the source checkout's main moves, the machine that serves Ouroboros installs it by itself.

- The scheduler's pass (`main_pass`, once a minute on the serving machine) compares main's commit in the checkout the
  install came from (installed.json's source) with the installed one (its commit). No git hook in anyone's repo.
- It acts only on a commit main has stayed on for a whole pass, never while that checkout is mid-merge, rebase or
  cherry-pick, and never again on a commit that failed. An install that recorded no commit only notes main the first
  time: the next commit is the first it installs.
- The runner (`ouroboros-task _main-lands`, its own process session, so it outlives the service it may restart) takes
  exactly that commit out of git (never the working tree), runs the checks AGENTS.md names for the areas it changed,
  then `ouroboros update --commit <sha> --gentle`: the service never stops; it starts again by itself at a quiet moment
  when its own code changed (bin/ouroboros restart_for, service/quiet.ts). A failed install puts the last commit back
  the same way. How it went is kept in status.json, which the service shows each page once.
- Settings › Machines › "Install main as it lands" (machine.update_from_main): unset, it is on only for an install
  made from a git checkout."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from .base import ENTRY, SHARE, STORE

DIR = os.path.join(STORE, ".main-lands")
STATE = os.path.join(DIR, "state.json")
STATUS = os.path.join(DIR, "status.json")
LOCK = os.path.join(DIR, "running")
CHECK_TIMEOUT_S = 20 * 60
INSTALL_TIMEOUT_S = 20 * 60


class CheckFailed(Exception):
    pass


def _read(path, default):
    try:
        with open(path) as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(v, f)
    os.replace(tmp, path)


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def decide(st, *, on, installed, main, busy):
    """What the pass does now: "none", "wait" (looked, not yet) or "go" (install main), and the state to keep. It acts
    only when main moved past the commit main lands knows is installed (st.landed): an install of anything else (a
    branch, a tree with changes, which records no commit) is the person's, and it stands down until main is installed
    again."""
    if not on or not main:
        return "none", st
    if not st.get("landed") or installed == main:
        # the first look, or main is what is installed: from here on main moving is news
        return "none", dict(st, landed=main) if st.get("landed") != main else st
    if installed != st["landed"] or main == st.get("failed"):
        return "none", st
    if busy or st.get("seen") != main:
        return "wait", dict(st, seen=main)
    return "go", st


def mid_merge(repo):
    """The worktree that has main checked out is in the middle of a merge, rebase or cherry-pick."""
    out = git(repo, "worktree", "list", "--porcelain") or ""
    for block in out.split("\n\n"):
        lines = block.splitlines()
        path = next((x[9:] for x in lines if x.startswith("worktree ")), None)
        if path and "branch refs/heads/main" in lines:
            gd = git(path, "rev-parse", "--absolute-git-dir")
            if gd and any(os.path.exists(os.path.join(gd, n)) for n in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD")):
                return True
    return False


def bun():
    """Bun, as the installer finds it (bin/ouroboros bun_path): on PATH, else where bun.sh puts it (a scheduler's PATH
    is bare)."""
    return shutil.which("bun") or next((p for p in (os.path.expanduser("~/.bun/bin/bun"), "/opt/homebrew/bin/bun", "/usr/local/bin/bun")
                                        if os.access(p, os.X_OK)), "bun")


def checks_for(changed):
    """(name, argv, cwd under the commit's copy, tests) for the areas changed, per AGENTS.md: always the shared copies'
    check and a shell parse of each script; the type check and the tests of web/, service/ and core/; ouroboros-task's
    tests; the installer's tests. A check with tests=True holds main back only for a test that passed at the installed
    commit (a suite already red there doesn't); every other check must pass."""
    out = [("sync-shared", ["bin/sync-shared", "--check"], ".", False)]
    for f in changed:
        if f.endswith(".sh"):
            out.append((f"bash -n {f}", ["bash", "-n", f], ".", False))
    tops = {f.split("/", 1)[0] for f in changed}
    js = [t for t in ("service", "core", "web") if t in tops]
    b = bun()
    if js or {"package.json", "bun.lock", "tsconfig.json"} & set(changed):
        out += [("bun install", [b, "install", "--frozen-lockfile"], ".", False), ("plugins", [b, "web/build-plugins.ts"], ".", False),
                ("tsc", [b, "x", "tsc", "--noEmit", "-p", "."], ".", False)]
        if "web" in js:
            out += [("web build", [b, "run", "build"], ".", False), ("bun test web", [b, "test", "web"], ".", True)]
        if "service" in js or "core" in js:
            out.append(("bun test service core", [b, "test", "service", "core"], ".", True))
    if any(f.startswith("mods/tasks/") for f in changed):
        out.append(("ouroboros-task tests", [sys.executable, "-m", "unittest", "test_ouroboros_task"], "test", True))
    if any(f in ("bin/ouroboros", "install.sh") for f in changed):
        out.append(("installer tests", [sys.executable, "-m", "unittest", "test_install"], "test", True))
    return out


EVERY_AREA = ["web/x", "service/x", "core/x", "mods/tasks/x", "bin/ouroboros", "package.json"]

FAIL_LINE = re.compile(r"^\(fail\) (.+?)(?: \[[\d.]+m?s\])?$|^(?:FAIL|ERROR): (.+)$", re.M)


def failing(out, code=None):
    """The tests a run says failed (bun's "(fail)" lines, unittest's FAIL:/ERROR: lines); a failed run that names none
    failed as a whole."""
    names = {a or b for a, b in FAIL_LINE.findall(out)}
    return names or ({"(the run itself)"} if code else set())


def _run(name, argv, where):
    try:
        p = subprocess.run(argv, cwd=where, capture_output=True, text=True, timeout=CHECK_TIMEOUT_S, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise CheckFailed(f"{name}: still running after {CHECK_TIMEOUT_S // 60} minutes")
    except OSError as e:
        raise CheckFailed(f"{name}: {e.strerror}")
    return p


def run_checks(work, changed, base=None):
    """Each check in the commit's copy; a tests check that fails is run in the installed commit's copy too (base(): its
    folder, made ready by the same setup checks) and holds main back only for what newly fails."""
    ready = []
    for name, argv, cwd, tests in checks_for(changed):
        p = _run(name, argv, os.path.join(work, cwd))
        if p.returncode == 0:
            if not tests:
                ready.append((name, argv, cwd))
            continue
        if not tests or base is None:
            tail = (p.stderr.strip() or p.stdout.strip()).splitlines()[-3:]
            raise CheckFailed(f"{name} failed" + (f": {' / '.join(tail)}" if tail else ""))
        now = failing(p.stdout + "\n" + p.stderr, p.returncode)
        old = base()
        for n, a, c in ready:
            _run(n, a, os.path.join(old, c))
        b = _run(name, argv, os.path.join(old, cwd))
        new = sorted(now - failing(b.stdout + "\n" + b.stderr, b.returncode))
        if new:
            raise CheckFailed(f"{name}: newly failing: {', '.join(new[:5])}" + (f" and {len(new) - 5} more" if len(new) > 5 else ""))


QUIET_WAIT_S = 30 * 60


def _health():
    """The local service's own health answer (port from its service.json), or None when none answers."""
    import urllib.request
    from .base import WHERE
    try:
        with open(os.path.join(WHERE.path("service"), "service.json")) as f:
            port = int(json.load(f).get("port") or 0)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
            return json.loads(r.read().decode())
    except (OSError, ValueError, TypeError):
        return None


def wait_quiet(get=_health, every=5, timeout=QUIET_WAIT_S):
    """A quiet moment to stop the service: no call on, nothing on its way (service/quiet.ts). True when one came (or
    no service answers), False when none did in time."""
    end = time.monotonic() + timeout
    while True:
        h = get()
        if not h or (not h.get("calls") and h.get("quiet", True)):
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(every)


def _tail(p):
    return " / ".join((p.stderr.strip() or p.stdout.strip()).splitlines()[-3:])


def land(repo, frm, to, *, installer, status=STATUS, run_checks=run_checks, quiet=wait_quiet):
    """Check, then at a quiet moment install `to` gently; on a failed install, `frm` again. True when `to` is
    installed, False when it failed, None when no quiet moment came (tried again on a later pass)."""
    n = int(git(repo, "rev-list", "--count", f"{frm}..{to}") or 0) if frm else 0
    said = {"from": frm, "to": to, "n": n, "subject": git(repo, "log", "-1", "--format=%s", to) or "", "at": int(time.time() * 1000)}
    _write(status, dict(said, state="checking"))
    work = tempfile.mkdtemp(prefix="ouroboros-main-check-")
    base_dir = []

    def take(sha, dest):
        arch = subprocess.Popen(["git", "-C", repo, "archive", sha], stdout=subprocess.PIPE)
        subprocess.run(["tar", "-x", "-C", dest], stdin=arch.stdout, capture_output=True)
        arch.stdout.close()
        arch.wait()
        return dest

    def base():
        # the installed commit's copy, only when a suite fails and needs comparing
        if not base_dir:
            base_dir.append(take(frm, tempfile.mkdtemp(prefix="ouroboros-main-base-")))
        return base_dir[0]
    try:
        take(to, work)
        known = git(repo, "diff", "--name-only", f"{frm}..{to}") if frm else None
        # what changed isn't known (no installed commit, or it is gone): every area's checks
        changed = known.splitlines() if known is not None else EVERY_AREA
        try:
            run_checks(work, changed, base if frm else None)
        except CheckFailed as e:
            _write(status, dict(said, state="failed", error=f"checks failed ({e}): nothing was installed", at=int(time.time() * 1000)))
            return False
    finally:
        for d in [work, *base_dir]:
            shutil.rmtree(d, ignore_errors=True)
    if not quiet():
        return None
    _write(status, dict(said, state="installing"))

    def install(sha):
        try:
            return subprocess.run([*installer, "update", "--commit", sha, "--gentle", "--source", repo], capture_output=True, text=True,
                                  timeout=INSTALL_TIMEOUT_S, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess([], 1, "", f"still installing after {INSTALL_TIMEOUT_S // 60} minutes")
    p = install(to)
    if p.returncode == 0:
        _write(status, dict(said, state="ok", at=int(time.time() * 1000)))
        return True
    why = _tail(p) or "the install failed"
    back = install(frm) if frm else None
    put = "the last one was put back" if back is not None and back.returncode == 0 else \
        f"putting the last one back failed too ({_tail(back) if back is not None else 'none known'}): run `ouroboros doctor`"
    _write(status, dict(said, state="failed", error=f"{why}; {put}", at=int(time.time() * 1000)))
    return False


# ---- the scheduler's side ---------------------------------------------------------------------------------------

def record():
    return _read(os.path.join(SHARE, "installed.json"), {})


def is_on(rec):
    from .settings import machine_option
    v = machine_option("update_from_main", None)
    if v is not None:
        return bool(v)
    src = rec.get("source") or ""
    return bool(src) and os.path.exists(os.path.join(src, ".git"))


def running():
    try:
        with open(LOCK) as f:
            pid = int(f.read().strip() or 0)
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def main_pass(report):
    """Once a minute on the serving machine: start the runner when main has a new commit to install."""
    from .home import main_here
    if not main_here() or running():
        return
    rec = record()
    src = rec.get("source") or ""
    if not is_on(rec) or not os.path.exists(os.path.join(src, ".git")):
        return
    main = git(src, "rev-parse", "--verify", "--quiet", "refs/heads/main")
    st = _read(STATE, {})
    act, st2 = decide(st, on=True, installed=rec.get("commit"), main=main, busy=mid_merge(src))
    if st2 != st:
        _write(STATE, st2)
    if act != "go":
        return
    frm = rec.get("commit")
    os.makedirs(DIR, exist_ok=True)
    log = open(os.path.join(DIR, "runner.log"), "ab")
    p = subprocess.Popen([sys.executable, ENTRY, "_main-lands", src, frm or "", main], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         start_new_session=True, cwd=os.path.expanduser("~"))
    with open(LOCK, "w") as f:
        f.write(str(p.pid))
    report["main_lands"] = f"installing {main[:12]}"


def cmd_run(a):
    """`ouroboros-task _main-lands <checkout> <from> <to>`: the runner, started by main_pass."""
    with open(LOCK, "w") as f:
        f.write(str(os.getpid()))
    try:
        installer = [sys.executable, os.path.join(SHARE, "bin", "ouroboros")]
        ok = land(a.checkout, a.frm or None, a.to, installer=installer)
        if ok is False:
            st = _read(STATE, {})
            _write(STATE, dict(st, failed=a.to))
        return 0 if ok else 1
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass
