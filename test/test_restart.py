"""service/restart.sh for another machine's agent: it runs there, over hc (SHEP-107)."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

def read(p):
    with open(p) as f:
        return f.read()


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "service", "restart.sh")

# A fake hc: logs each call (and what came on stdin); `exec` answers as the other machine would, `machine ls` says
# whether that machine is reachable.
FAKE_HC = r"""#!/usr/bin/env bash
log=$FAKE_DIR/calls
printf '%s\n' "$*" >>"$log"
case $1 in
  exec)
    cat >"$FAKE_DIR/stdin"
    printf '%s\n' "$@" >"$FAKE_DIR/exec-args"
    [ "$FAKE_STATE" = connected ] || exit 1
    echo t9 ;;
  machine) printf '{"machines":[{"name":"vmb","state":"%s"}]}\n' "$FAKE_STATE" ;;
  *) echo "the local core was used: $*" >&2; exit 9 ;;
esac
"""


class RemoteRestart(unittest.TestCase):
    def run_script(self, state, env=None):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bin"))
        hc = os.path.join(d, "bin", "hc")
        with open(hc, "w") as f:
            f.write(FAKE_HC)
        os.chmod(hc, 0o755)
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "FAKE_DIR": d, "FAKE_STATE": state, **(env or {})}
        r = subprocess.run(["bash", SCRIPT, "vmb/t2", json.dumps(["claude", "--model", "sonnet"])], env=e,
                           capture_output=True, text=True, timeout=30)
        return r, d

    def test_runs_on_its_machine(self):
        r, d = self.run_script("connected", {"OUROBOROS_RESTART_CHAT": "pane1", "OUROBOROS_RESTART_RESUME": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "vmb/t9")
        args = read(os.path.join(d, "exec-args")).split("\n")
        self.assertEqual(args[:3], ["exec", "--on", "vmb"])
        self.assertIn("OUROBOROS_RESTART_CHAT=pane1", args)
        self.assertIn("OUROBOROS_RESTART_RESUME=1", args)
        # the script itself goes over, with that machine's own address for the agent
        tail = args[args.index("--") + 1:]
        self.assertEqual(tail[:3], ["bash", "-s", "t2"])
        self.assertEqual(json.loads(tail[3]), ["claude", "--model", "sonnet"])
        self.assertEqual(read(os.path.join(d, "stdin")), read(SCRIPT))
        # nothing ran on this machine's core
        self.assertTrue(all(c.startswith("exec ") for c in read(os.path.join(d, "calls")).splitlines()))

    def test_no_env_without_a_chat(self):
        r, d = self.run_script("connected")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("--env", read(os.path.join(d, "exec-args")).split("\n"))

    def test_offline_says_so(self):
        r, _ = self.run_script("disconnected")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr.strip(), "vmb is offline. Try again once it's back.")
        self.assertEqual(r.stdout, "")


# A fake hc for an agent on this machine: `get` answers its record, `run` logs its arguments.
LOCAL_HC = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >>"$FAKE_DIR/calls"
case $1 in
  get) echo '{"address":"t2","cwd":"/tmp","labels":{"ouroboros.chat":"vmb/p7","ouroboros.role":"coordinator"}}' ;;
  run) printf '%s\n' "$@" >"$FAKE_DIR/run-args"; echo '{"address":"t9"}' ;;
  ls) echo '{"terminals":[]}' ;;
esac
"""


class ChatLabel(unittest.TestCase):
    """The new agent's ouroboros.chat holds its pane as its own machine names it, never a window's "<machine>/<pane>"
    (GitHub #761: another machine's window then misses the pane and ends the agent)."""

    def restart(self, env):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bin"))
        hc = os.path.join(d, "bin", "hc")
        with open(hc, "w") as f:
            f.write(LOCAL_HC)
        os.chmod(hc, 0o755)
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "HERDR_APP_HOME": d, "FAKE_DIR": d, "OUROBOROS_RESTART_RESUME": "1", **env}
        r = subprocess.run(["bash", SCRIPT, "t2", json.dumps(["claude", "--resume", "s1"])], env=e,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "t9")
        return read(os.path.join(d, "run-args")).split("\n")

    def test_window_name_from_the_chat(self):
        self.assertIn("ouroboros.chat=p7", self.restart({"OUROBOROS_RESTART_CHAT": "vmb/p7"}))

    def test_window_name_from_its_label(self):
        args = self.restart({})
        self.assertIn("ouroboros.chat=p7", args)
        self.assertNotIn("ouroboros.chat=vmb/p7", args)


class NoTab(unittest.TestCase):
    """GitHub #980: a Guide the service started without the window (a web-only install, service/spaces.ts) has
    a space but no tab or chat. restart.sh quit at its first guard without a word, and the remote side dropped its
    stderr: all anyone saw was "It didn't restart". It restarts in the background under its space now, and a
    restart that can't says why, across machines too."""

    def restart(self, labels, env=None, argv=("claude", "--resume", "s1"), state="idle"):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bin"))
        hc = os.path.join(d, "bin", "hc")
        rec = json.dumps({"address": "t2", "cwd": "/tmp", "template": "assistant", "labels": labels, "status": {"state": state}})
        with open(hc, "w") as f:
            f.write(LOCAL_HC.replace(LOCAL_HC.split("\n")[3], f"  get) echo '{rec}' ;;"))
        os.chmod(hc, 0o755)
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "HERDR_APP_HOME": d, "FAKE_DIR": d, "OUROBOROS_RESTART_RESUME": "1", **(env or {})}
        r = subprocess.run(["bash", SCRIPT, "t2", json.dumps(list(argv))], env=e, capture_output=True, text=True, timeout=30)
        p = os.path.join(d, "run-args")
        return r, (read(p).split("\n") if os.path.exists(p) else None)

    def test_a_space_alone_restarts_in_the_background(self):
        r, args = self.restart({"ouroboros.space": "sp1", "ouroboros.coordinator.space": "sp1", "ouroboros.role": "coordinator"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "t9")
        self.assertIn("--keep", args)
        for label in ("ouroboros.space=sp1", "ouroboros.coordinator.space=sp1", "ouroboros.role=coordinator"):
            self.assertIn(label, args)
        self.assertFalse(any(a.startswith("ouroboros.tab=") for a in args), "no empty tab label")

    def test_chat_picker_does_not_restart_a_busy_assistant(self):
        r, args = self.restart({"ouroboros.space": "sp1"}, {"OUROBOROS_RESTART_WHEN_IDLE": "1"}, state="working")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Wait for this turn to finish", r.stderr)
        self.assertIsNone(args)

    def test_nowhere_to_go_says_why(self):
        r, args = self.restart({"ouroboros.role": "coordinator"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("t2 has no space, tab or chat to restart into.", r.stderr)
        self.assertIsNone(args)

    def test_the_other_machine_says_why(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bin"))
        hc = os.path.join(d, "bin", "hc")
        with open(hc, "w") as f:
            f.write(FAKE_HC.replace("    echo t9 ;;", '    [ -n "$FAKE_WHY" ] && { echo "$FAKE_WHY" >&2; exit 1; }\n    echo t9 ;;'))
        os.chmod(hc, 0o755)
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "FAKE_DIR": d, "FAKE_STATE": "connected",
             "FAKE_WHY": "t2 has no space, tab or chat to restart into."}
        r = subprocess.run(["bash", SCRIPT, "vmb/t2", "[]"], env=e, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr.strip(), "It didn't restart on vmb: t2 has no space, tab or chat to restart into.")


class Bash32(unittest.TestCase):
    """macOS's /bin/bash is 3.2, without bash 4's mapfile and readarray (GitHub #736): restart.sh still restarts."""

    def restart(self, env):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bin"))
        hc = os.path.join(d, "bin", "hc")
        with open(hc, "w") as f:
            f.write(LOCAL_HC)
        os.chmod(hc, 0o755)
        # BASH_ENV runs before the script: it takes bash 4's builtins away, as on bash 3.2.
        old = os.path.join(d, "bash32")
        with open(old, "w") as f:
            f.write("enable -n mapfile readarray\n")
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "HERDR_APP_HOME": d, "FAKE_DIR": d, "BASH_ENV": old, **env}
        r = subprocess.run(["bash", SCRIPT, "t2", json.dumps(["claude", "--model", "a b"])], env=e,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "t9")
        return r, read(os.path.join(d, "run-args")).split("\n")

    def test_resume(self):
        r, args = self.restart({"OUROBOROS_RESTART_RESUME": "1"})
        self.assertNotIn("command not found", r.stderr)
        self.assertEqual(args[args.index("ouroboros-clean") + 1:][:3], ["claude", "--model", "a b"])
        self.assertIn("ouroboros.agent=claude", args)
        self.assertIn("agent.harness=claude", args)

    def test_handoff(self):
        r, args = self.restart({})
        self.assertNotIn("command not found", r.stderr)
        self.assertIn("ouroboros.agent=claude", args)
        self.assertIn("agent.harness=claude", args)


BARE_HC = r"""#!/usr/bin/env bash
case $1 in
  get) if [ -n "$FAKE_GET" ]; then echo "$FAKE_GET"; else echo '{"address":"t2","cwd":"/tmp","labels":{"ouroboros.space":"s1","ouroboros.tab":"t1"}}'; fi ;;
  run) printf '%s\n' "$@" >"$FAKE_DIR/run-args"
       for a in "$@"; do f="$HOME/.config/herdr-core/templates/$a.md"; [ -f "$f" ] && cp "$f" "$FAKE_DIR/one.md"; done
       echo '{"address":"t9","first_message":{"sent":true}}' ;;
esac
"""


class BarePath(unittest.TestCase):
    """GitHub #1431: a herdr-core started outside a login shell (launchd, ssh) runs restart.sh, and every terminal it
    starts, with only /usr/bin:/bin. hc and claude live in ~/.local/bin: the script finds hc there, and the new agent's
    command finds claude where a fresh start does (core/clean-env.js AGENT_PATH)."""

    def restart(self, env, mcp=None):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        own = os.path.join(d, ".local", "bin")
        os.makedirs(own)
        os.makedirs(os.path.join(d, ".config", "herdr-core", "templates"))
        tools = [("hc", BARE_HC), ("claude", "#!/bin/sh\necho \"claude ran $*\"\n")] + ([("ouroboros-mcp", mcp)] if mcp else [])
        for name, body in tools:
            with open(os.path.join(own, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(own, name), 0o755)
        jq = shutil.which("jq")
        os.symlink(jq, os.path.join(own, "jq"))   # wherever jq is, not on the bare PATH unless it's in /usr/bin
        bare = {"PATH": "/usr/bin:/bin", "HOME": d}
        r = subprocess.run(["bash", SCRIPT, "t2", json.dumps(["claude", "--model", "sonnet"])],
                           env={**bare, "FAKE_DIR": d, **env}, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "t9")
        return d, bare, read(os.path.join(d, "run-args")).split("\n")

    def test_resume(self):
        d, bare, args = self.restart({"OUROBOROS_RESTART_RESUME": "1"})
        cmd = args[args.index("--") + 1:-1]
        ran = subprocess.run(cmd, env=bare, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.stdout.strip(), "claude ran --model sonnet", ran.stderr)

    # MCP Apps: the restarted agent's MCP servers go behind ouroboros-mcp (its --wrap there), in the resume and the handoff
    FAKE_WRAP = ("#!/bin/sh\n[ \"$1\" = --wrap ] || exit 2; shift 2\n"
                 "a=$1; shift; printf \"%s --mcp-config '/x/a b.json'\" \"$a\"; for w; do printf \" %s\" \"$w\"; done; echo\n")

    def test_resume_wraps_its_mcp_servers(self):
        d, bare, args = self.restart({"OUROBOROS_RESTART_RESUME": "1"}, mcp=self.FAKE_WRAP)
        cmd = args[args.index("--") + 1:-1]
        ran = subprocess.run(cmd, env=bare, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.stdout.strip(), "claude ran --mcp-config /x/a b.json --model sonnet", ran.stderr)

    def test_handoff_wraps_its_mcp_servers(self):
        d, bare, _ = self.restart({}, mcp=self.FAKE_WRAP)
        line = next(x for x in read(os.path.join(d, "one.md")).splitlines() if x.startswith("command: "))
        ran = subprocess.run(["sh", "-c", line[len("command: "):]], env=bare, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.stdout.strip(), "claude ran --mcp-config /x/a b.json --model sonnet", ran.stderr)

    ROLE_WRAP = ("#!/bin/sh\n[ \"$1\" = --wrap ] || exit 2; shift 2\n"
                 "echo \"${OUROBOROS_ROLE-unset}|${OUROBOROS_MCP_SET-unset}\" > \"$HOME/seen\"; echo \"$*\"\n")

    def test_the_wrap_is_told_who_the_restarted_agent_is_for(self):
        """Behaviour of restart.sh's role: a coordinator is a Guide, a task's agent a worker (with its archetype's mcp), a
        reviewer or helper itself, any other agent none. Each runs the command the script built, with a bare environment."""
        def labels(**kv):
            return json.dumps({"address": "t2", "cwd": "/tmp", "labels": {"ouroboros.space": "s1", "ouroboros.tab": "t1", **kv}})
        cases = [("coordinator", {"FAKE_GET": json.dumps({"address": "t2", "cwd": "/tmp", "template": "assistant", "labels": {"ouroboros.space": "s1", "ouroboros.tab": "t1"}})}, "guide|unset"),
                 ("task", {"FAKE_GET": labels(**{"ouroboros.task": "dev#1"})}, "worker|unset"),
                 ("task with mcp", {"FAKE_GET": labels(**{"ouroboros.task": "dev#1", "ouroboros.mcp": "notes,docs"})}, "worker|notes,docs"),
                 ("a label with more than names", {"FAKE_GET": labels(**{"ouroboros.task": "dev#1", "ouroboros.mcp": "a;b"})}, "worker|unset"),
                 ("reviewer", {"FAKE_GET": labels(**{"ouroboros.role": "reviewer"})}, "reviewer|unset"),
                 ("helper", {"FAKE_GET": labels(**{"ouroboros.role": "helper"})}, "helper|unset"),
                 ("plain", {}, "|unset")]
        for name, env, want in cases:
            for mode in ({"OUROBOROS_RESTART_RESUME": "1"}, {}):
                d, bare, args = self.restart({**env, **mode}, mcp=self.ROLE_WRAP)
                if mode:
                    cmd = args[args.index("--") + 1:-1]
                else:
                    line = next(x for x in read(os.path.join(d, "one.md")).splitlines() if x.startswith("command: "))
                    cmd = ["sh", "-c", line[len("command: "):]]
                subprocess.run(cmd, env=bare, capture_output=True, text=True, timeout=30)
                self.assertEqual(read(os.path.join(d, "seen")).strip(), want, f"{name}, {'resume' if mode else 'handoff'}")

    def test_a_chat_parked_task_agent_keeps_its_mcp_label(self):
        """The chat path rebuilds the labels: a task agent parked behind a chat still keeps its archetype's mcp."""
        get = json.dumps({"address": "t2", "cwd": "/tmp", "labels": {"ouroboros.space": "s1", "ouroboros.tab": "t1",
                          "ouroboros.chat": "p7", "ouroboros.task": "dev#1", "ouroboros.mcp": "notes"}})
        d, _, args = self.restart({"FAKE_GET": get, "OUROBOROS_RESTART_RESUME": "1"}, mcp=self.ROLE_WRAP)
        self.assertIn("ouroboros.chat=p7", args)
        self.assertIn("ouroboros.mcp=notes", args)

    def test_a_failing_wrap_starts_it_as_it_was(self):
        d, bare, _ = self.restart({}, mcp="#!/bin/sh\nexit 1\n")
        line = next(x for x in read(os.path.join(d, "one.md")).splitlines() if x.startswith("command: "))
        ran = subprocess.run(["sh", "-c", line[len("command: "):]], env=bare, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.stdout.strip(), "claude ran --model sonnet", ran.stderr)

    def test_same_wrap_as_a_fresh_start(self):
        js = re.search(r"export const MCP_WRAP = `(.*)`;", read(os.path.join(ROOT, "core", "clean-env.js"))).group(1)
        sh = re.search(r"^mcpwrap='(.*)'$", read(SCRIPT), re.M).group(1)
        self.assertEqual(sh, js)

    def test_same_role_as_a_fresh_start(self):
        """The managed MCP set (docs/mcp-apps.md): a restarted Guide says it is one, as a fresh start does."""
        js = re.search(r"export const GUIDE_ROLE = `(.*)`;", read(os.path.join(ROOT, "core", "clean-env.js"))).group(1)
        sh = re.search(r'^rolewrap="(.*)"$', read(SCRIPT), re.M).group(1)
        self.assertEqual(sh.replace("$orole", "guide"), js)
        # every start that wraps the MCP servers says who it is for first
        uses = read(SCRIPT).count("$hookwrap $mcpwrap")
        self.assertGreater(uses, 0)
        self.assertEqual(read(SCRIPT).count("$rolewrap"), uses)
        self.assertIn("coordinator) orole=guide", read(SCRIPT))

    def test_same_hooks_as_a_fresh_start(self):
        """The context hooks (docs/ouroboros.md): restart.sh puts the dispatcher on the agent's flags as a fresh start does."""
        js = re.search(r"export const HOOK_WRAP = `(.*)`;", read(os.path.join(ROOT, "core", "clean-env.js"))).group(1)
        sh = re.search(r"^hookwrap='(.*)'$", read(SCRIPT), re.M).group(1)
        self.assertEqual(sh, js)
        # every agent start that wraps its MCP servers puts the hooks on first: a new start path can't skip them
        uses = read(SCRIPT).count("$mcpwrap")
        self.assertGreater(uses, 0)
        self.assertEqual(read(SCRIPT).count("$hookwrap $mcpwrap"), uses)

    def test_same_path_as_a_fresh_start(self):
        js = re.search(r"export const AGENT_PATH = `(.*)`;", read(os.path.join(ROOT, "core", "clean-env.js"))).group(1)
        sh = re.search(r"^apath='(.*)'$", read(SCRIPT), re.M).group(1)
        self.assertEqual(sh, js.replace("\\$", "$"))

    def test_handoff(self):
        d, bare, _ = self.restart({})
        line = next(x for x in read(os.path.join(d, "one.md")).splitlines() if x.startswith("command: "))
        ran = subprocess.run(["sh", "-c", line[len("command: "):]], env=bare, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.stdout.strip(), "claude ran --model sonnet", ran.stderr)


class Reset(unittest.TestCase):
    """Reset (a space's menu, Agents.reset): the Guide starts again with a new conversation and only its starting
    instructions, the template's words, never a handoff from the old one (its screen or log); a plain restart that
    can't resume still gets the handoff."""

    def restart(self, env, task=None, command=True, argv=True):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        os.makedirs(os.path.join(d, "bin"))
        if task is not None:   # a fake ouroboros-task: the Guide archetype `archetypes guide --space <id>` answers
            with open(os.path.join(d, "bin", "ouroboros-task"), "w") as f:
                f.write("#!/bin/sh\n" + task.replace("$D", d))
            os.chmod(os.path.join(d, "bin", "ouroboros-task"), 0o755)
        tpl = os.path.join(d, ".config", "herdr-core", "templates")
        os.makedirs(tpl)
        with open(os.path.join(tpl, "assistant.md"), "w") as f:
            f.write(f"---\nname: assistant\n{'command: claude' + chr(10) if command else ''}---\nYou are Ouroboros in this space.\n")
        rec = json.dumps({"address": "t2", "cwd": "/tmp", "template": "assistant",
                          "labels": {"ouroboros.space": "sp1", "ouroboros.coordinator.space": "sp1", "ouroboros.role": "coordinator"}})
        with open(os.path.join(d, "bin", "hc"), "w") as f:
            f.write(BARE_HC.replace(BARE_HC.split("\n")[2], f"  get) echo '{rec}' ;;"))
        os.chmod(os.path.join(d, "bin", "hc"), 0o755)
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "HERDR_APP_HOME": d, "FAKE_DIR": d, **env}
        r = subprocess.run(["bash", SCRIPT, "t2", *([json.dumps(["claude", "--model", "sonnet"])] if argv else [])], env=e, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "t9")
        one = read(os.path.join(d, "one.md"))
        return one[one.index("\n---\n") + 5:], d

    def restart_failing(self, env, task):
        """restart() for a template with no command and no argv, which must fail: (the process, its folder)."""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        os.makedirs(os.path.join(d, "bin"))
        with open(os.path.join(d, "bin", "ouroboros-task"), "w") as f:
            f.write("#!/bin/sh\n" + task.replace("$D", d))
        os.chmod(os.path.join(d, "bin", "ouroboros-task"), 0o755)
        tpl = os.path.join(d, ".config", "herdr-core", "templates")
        os.makedirs(tpl)
        with open(os.path.join(tpl, "assistant.md"), "w") as f:
            f.write("---\nname: assistant\n---\nYou are Ouroboros in this space.\n")
        rec = json.dumps({"address": "t2", "cwd": "/tmp", "template": "assistant",
                          "labels": {"ouroboros.space": "sp1", "ouroboros.coordinator.space": "sp1", "ouroboros.role": "coordinator"}})
        with open(os.path.join(d, "bin", "hc"), "w") as f:
            f.write(BARE_HC.replace(BARE_HC.split("\n")[2], f"  get) echo '{rec}' ;;"))
        os.chmod(os.path.join(d, "bin", "hc"), 0o755)
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": d, "HERDR_APP_HOME": d, "FAKE_DIR": d, **env}
        return subprocess.run(["bash", SCRIPT, "t2"], env=e, capture_output=True, text=True, timeout=30), d

    def test_reset_gets_only_its_instructions(self):
        body, d = self.restart({"OUROBOROS_RESTART_FRESH": "1"})
        self.assertEqual(body.strip(), "You are Ouroboros in this space.")
        self.assertFalse(os.path.exists(os.path.join(d, "data", "coordinator", "handoff")), "no screen kept for a reset")
        self.assertTrue(any(a.startswith("ouroboros-reset-") for a in read(os.path.join(d, "run-args")).split("\n")), "its chat says New session")

    def test_a_restart_still_hands_over(self):
        body, _ = self.restart({})
        self.assertTrue(body.startswith("You are Ouroboros in this space.\n\nYou are taking over this tab"), body)

    def test_a_guide_restarts_as_its_spaces_archetype(self):
        """Item 7: ouroboros-task archetypes guide names the composed file; its words replace the template's."""
        task = ('[ "$*" = "archetypes guide --space sp1" ] || exit 9\n'
                'printf "GUIDE WORDS\\n\\nLEAD WORDS\\n" > "$D/lead.md"; echo "$D/lead.md"\n')
        body, _ = self.restart({"OUROBOROS_RESTART_FRESH": "1"}, task)
        self.assertEqual(body.strip(), "GUIDE WORDS\n\nLEAD WORDS")
        body, _ = self.restart({}, task)
        self.assertTrue(body.startswith("GUIDE WORDS\n\nLEAD WORDS\n\nYou are taking over this tab"), body)

    def test_a_template_with_no_command_is_refused_in_plain_words(self):
        """herdr-core starts no template without a `command:` (terminal.run: invalid_template): the restart says so,
        starts nothing and leaves no one-off behind, archetype or none."""
        task = ('printf "GUIDE WORDS\\n" > "$D/lead.md"; echo "$D/lead.md"\n')
        for t in (task, "exit 0\n"):
            r, d = self.restart_failing({"OUROBOROS_RESTART_FRESH": "1"}, t)
            self.assertEqual(r.returncode, 1)
            self.assertIn("The assistant template has no command: line. Add one, or pick the Guide's agent in Settings", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "run-args")), "nothing was started")
            self.assertEqual([f for f in os.listdir(os.path.join(d, ".config", "herdr-core", "templates")) if f != "assistant.md"], [])

    def test_no_archetype_or_a_failing_one_keeps_the_template(self):
        for task in ("exit 0\n", "echo 'ouroboros-task: No archetype' >&2; exit 1\n", "echo /nowhere/x.md\n"):
            body, _ = self.restart({"OUROBOROS_RESTART_FRESH": "1"}, task)
            self.assertEqual(body.strip(), "You are Ouroboros in this space.", task)


if __name__ == "__main__":
    unittest.main()
