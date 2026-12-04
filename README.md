# Ouroboros

A team of agents on your machines, growing toward a team that measures and improves itself.

Tell a Guide what needs doing. It breaks the work into tasks, gives each agent an archetype and a brief, and brings decisions back to you. Ouroboros runs on [herdr-core](https://herdr.dev), which holds the agents' terminals and connects your machines. The web app is where you talk to the team, follow its work and decide what lands.

[![Ouroboros on a desktop and phone](assets/ouroboros-launch.webp)](assets/ouroboros-launch.mp4)

## The team today

**Okeanos** is the root Guide. Each **space** has its own Guide and chat; **streams** group spaces in the sidebar. Tasks can run in separate git worktrees, with fresh reviewers and cards for questions, permissions and approval.

**Archetypes** give the team reusable roles. A specialised archetype extends a parent, adding only what it needs. Tasks record the composed archetype's version, and your archetypes sync between connected machines. Guides can have their own archetypes too.

## The agentic loop

The outer loop belongs to the Guide and you; the inner loop belongs to the task's agent:

```text
intake → orient → plan → build → verify → ship → report
└──── Guide ─────┘   └── task ──┘    you    task → Guide
```

The Guide gathers context and plans the work. A task acts, checks real evidence—tests, command output, files and independent review—and tries again until it meets its goal, stalls or needs input. Review and merge settings govern how it reaches you. A task reports its outcome and evidence, not just that it finished.

The direction draws on [agentic-dev-configs' Claude workflow](https://github.com/ericlakich/agentic-dev-configs/tree/main/Claude). The [design and build status](docs/ouroboros.md) distinguish today's task workflow from the planned outer-loop ledger, explicit exit tests and automated verification.

## Context when it matters

Context should arrive just in time through harness hooks, close to the work that needs it. The dispatcher and layered context rules are built for Claude Code and Codex, within each harness's hook support:

- **SessionStart** gives bearings, a report contract and a stall rule.
- **PreToolUse** supplies matching rules for a path or command, once per session.
- **PostToolUse** flags edits to agent-workflow files for review.
- **Stop** records the report and checks for workflow changes; **UserPromptSubmit** brings those findings into the next prompt.

Rule injections are logged locally. Hooks are supplied at launch; harnesses without them receive context in the launch brief. Moving the remaining long role instructions into small, timely rules is still ahead.

## Where it's heading

**Dreamers** will be the permanent stream that watches the team: arranging streams, tending memory and context, reassessing archetypes and choosing models from measured outcomes. Scorecards, nested streams, stream Guides, the knowledge-graph contract and checked, reversible policy changes are planned—not working features yet.

The outer loop will gain a durable plan record, explicit exit tests, a verifier and an adversary. **pi** is the planned harness for direct control of per-turn context and loop budgets; its context extension is not built. The [design](docs/ouroboros.md) lists each build unit and its exit test.

## Install

Ouroboros 3.2.33 runs on macOS or Linux. Start with herdr-core 0.1.17+, Python 3.8+, Git, Tailscale and Claude Code or Codex installed and signed in. The Herdr desktop app is optional; the installer gets Bun if needed.

From a clone of this repository:

```bash
./install.sh --dry-run
./install.sh
ouroboros doctor
```

Open the link from `doctor` on your tailnet, create a space for a folder and write in its chat. [Install details](docs/install.md) cover prerequisites and options; [upgrading](docs/upgrading.md) covers updates.

Ouroboros is [MIT licensed](LICENSE). Your agents still use their providers and incur their usual charges. Review and brief instructions are guidance, not a security boundary; your agents' permissions still matter.

[Develop](docs/develop.md) · [Plugins](docs/plugins.md) · [Agent accounts and provider rules](docs/agents-and-terms.md)

---

Built on [Shepherdr](https://github.com/eliasstravik/shepherdr).
