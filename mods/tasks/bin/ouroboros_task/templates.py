"""The instructions agents start with: ~/.config/herdr-core/templates, and the built-in ones."""

import hashlib
import os
import re

from .base import SHARE
from .settings import OLD_INSTRUCTIONS, TEMPLATES


WORKER_MD_BEFORE_NEWS = """You work on one Herdr task. Stay within the task's scope and folder.
- Your brief ends with a Settings block: one line per setting that shapes how you work. A line ending in parentheses says who changed it from Herdr's default. Where the brief's own words say otherwise, they win.
- Commit as you go, with clear messages. Don't merge, push, rebase shared branches or start other agents unless the task says so (the reviewer of your own review is fine).
- If something blocks you or the task is unclear, ask in your chat and wait.
- Say how it's going: at the start and at each natural step, run the `ouroboros-task status` command given at the end of your brief with what you're doing now (at most 40 characters), how far through the whole task you are and about how long is left. The person sees it in the Tasks panel.
- Run the project's checks before you say you're done.
- Review, when the Settings block says Review: on. Commit, then have fresh eyes that didn't write the change review it, read-only: a subagent, or a headless run of the Reviewer line's CLI with its model and effort (`codex exec --sandbox read-only "<prompt>" < /dev/null`, `claude -p --permission-mode plan "<prompt>" < /dev/null`: without `< /dev/null` they wait for input forever), your choice. Give it the brief, the diff against the base branch and ~/.ouroboros/instructions/reviewer.md. It reports what the change broke, left undone or added beyond the brief, each with proof and a level: blocker (breaks or loses people's work, or unsafe), major (someone would hit it, or it proves a claim false), minor (rarely hit, or style). Fix every finding at or above Must fix, commit, and review again; stop once a round finds none at or above it, or after Review rounds. Never agree with a finding just to end the loop: one you judge wrong goes in your summary with why, as do findings below the bar.
- When the work is finished, run the `ouroboros-task ready` command given at the end of your brief, with a short summary. That puts the task in Ready for the person, who accepts it. Never mark a task done yourself. Merging then goes as the Merge line says; don't merge yourself unless told.
"""

# Since task news: why it waits is the agent's own status line, and its ask one full question.
WORKER_MD_BEFORE_TEMPLATES = WORKER_MD_BEFORE_NEWS.replace(
    "- If something blocks you or the task is unclear, ask in your chat and wait.\n",
    "- If something blocks you or the task is unclear, ask in your chat and wait. Before you ask the person or stop to wait, "
    "set your status line to why, in your own words (the `ouroboros-task status` command below, at most 40 characters, e.g. "
    "\"Needs a go to screenshot the menu\"): the person and the Guide see it. End your message with one full question "
    "that names what you need and why (\"Can I take the window for 30s to screenshot the More menu?\"), never a bare \"Go?\".\n")
# Since the roles are templates: the reviewer's words are in its template.
WORKER_MD_BEFORE_GATE = WORKER_MD_BEFORE_TEMPLATES.replace("~/.ouroboros/instructions/reviewer.md", "~/.config/herdr-core/templates/reviewer.md")
# Since ready waits for a reviewed final commit (HERD-49), with GitHub news and "For AGENTS.md".
REVIEW_GATE = (" After each round, record it on the commit it reviewed with the `ouroboros-task reviewed` command given at the end "
               "of your brief: `ready` refuses a final commit no round was recorded on. Rounds used and your final commit "
               "unreviewed: say why in your chat, set your status line to it and end your turn; only your Guide can add a round.")
AFTER_READY = ("- After ready, GitHub news on your pull request may arrive (a <ouroboros-github> message: a failed check, a review "
               "or comment with words). A failure your change caused: fix it. One outside it (the base is red too): say so in "
               "one line. A clear wish that fits the brief: do it. Anything else: ask the person in one short message. Then "
               "run ready again.\n"
               "- Anything about setting up or testing this repo that the next agent would need and AGENTS.md lacks: add "
               "`--agents-md \"<one line>\"` to your ready command. The Guide decides whether it goes in; never commit it yourself.\n")
_REVIEW_END = "as do findings below the bar."
WORKER_MD_BEFORE_SUMMARY = WORKER_MD_BEFORE_GATE.replace(_REVIEW_END, _REVIEW_END + REVIEW_GATE) + AFTER_READY
# Since the ready summary is short and for the person (HERD-64, as Ouroboros's).
READY_LINE = ("- When the work is finished, run the `ouroboros-task ready` command given at the end of your brief, with a short summary.")
SUMMARY_RULE = ("- When the work is finished, run the `ouroboros-task ready` command given at the end of your brief. Its summary is for "
                "the person, like explaining it to a five-year-old: at most 160 characters of plain words on what they now see or "
                "can do (\"The Accept card is bigger and starts with a short summary\"), no file names, flags, numbers or jargon. "
                "Technical detail goes in `--details \"…\"` (any length, folded in the Accept card) or your proof; ready refuses "
                "a longer summary.")
WORKER_MD_BEFORE_ESTIMATE = WORKER_MD_BEFORE_SUMMARY.replace(READY_LINE, SUMMARY_RULE)
# Since time left waits for a real estimate (HERD-72): no --left at the start.
ESTIMATE_OLD = "how far through the whole task you are and about how long is left. The person sees it in the Tasks panel."
ESTIMATE_RULE = ("how far through the whole task you are (`--done`). Leave out `--left` at the start: add about how long is left "
                 "only once you know the work well enough for a real estimate, never a first guess. The person sees it in the Tasks panel.")
WORKER_MD_BEFORE_CUT = WORKER_MD_BEFORE_ESTIMATE.replace(ESTIMATE_OLD, ESTIMATE_RULE)
# Since a longer status line is cut at a word (HERD-84, as Ouroboros's): the agent knows before it writes one.
CUT_OLD = "with what you're doing now (at most 40 characters), how far"
CUT_RULE = "with what you're doing now (at most 40 characters; a longer one is cut at a word), how far"
WORKER_MD_BEFORE_DETAILS = WORKER_MD_BEFORE_CUT.replace(CUT_OLD, CUT_RULE)
# Since details are short markdown bullets, not one dense paragraph (HERD-85).
DETAILS_OLD = ("Technical detail goes in `--details \"…\"` (any length, folded in the Accept card) or your proof; ready refuses "
               "a longer summary.")
DETAILS_RULE = ("Ready refuses a longer summary. Technical detail goes in your proof or in `--details \"…\"` (folded in the "
                "Accept card): a few short bullets in plain words, one `- ` per line: what changed for the person first, then how "
                "it was checked; file names only where they help; never one dense paragraph.")
WORKER_MD_BEFORE_LEFT = WORKER_MD_BEFORE_DETAILS.replace(DETAILS_OLD, DETAILS_RULE)
# Since every status gives the time left, a rough guess beats none (SHEP-13).
LEFT_OLD = ("Leave out `--left` at the start: add about how long is left only once you know the work well enough for a real "
            "estimate, never a first guess.")
LEFT_RULE = ("Always add `--left` with your best estimate of how long is left (like 20m or 2h), from your very first status "
             "on, and update it at every step as you learn more. A rough guess beats none.")
WORKER_MD_BEFORE_SUBAGENTS = WORKER_MD_BEFORE_LEFT.replace(LEFT_OLD, LEFT_RULE)
# Since a review runs as a helper agent people see, an hc child of the worker, never headless (SHEP-54).
SUBAGENTS_OLD = ("read-only: a subagent, or a headless run of the Reviewer line's CLI with its model and effort (`codex exec "
                 "--sandbox read-only \"<prompt>\" < /dev/null`, `claude -p --permission-mode plan \"<prompt>\" < /dev/null`: "
                 "without `< /dev/null` they wait for input forever), your choice. Give it the brief, the diff against the base "
                 "branch and ~/.config/herdr-core/templates/reviewer.md. It reports")
SUBAGENTS_RULE = ("read-only, as your own helper agent that people can watch and open: the Reviewer line's CLI with its model "
                  "and effort, interactive, started as your child with `hc run --bg --name <your task id, lower case>-review "
                  "--label \"ouroboros.task=$OUROBOROS_BROWSER_TASK\" --label ouroboros.role=reviewer --label ouroboros.agent=<codex or "
                  "claude> -- <its command> \"<prompt>\"`, its command `codex --sandbox read-only --ask-for-approval never` "
                  "or `claude --permission-mode plan` (never `codex exec` or `claude -p`: nobody sees those). Its prompt gives "
                  "it the brief, the diff against the base branch and ~/.config/herdr-core/templates/reviewer.md, and asks for "
                  "its findings as its last message. It shows in your chat as a subagent and ends with you. Wait for it with "
                  "`hc wait <its name> --timeout 600` (again on a timeout, or while it says turn 0: it hadn't started), read its report with `hc read <its name> --lines "
                  "400`, then end it with `hc kill <its name>`. Any other helper agent you want (research, a second opinion) "
                  "goes the same way, labelled ouroboros.role=helper. The reviewer reports")
WORKER_MD_BEFORE_FEEDBACK = WORKER_MD_BEFORE_SUBAGENTS.replace(SUBAGENTS_OLD, SUBAGENTS_RULE)
# Since agents offer feedback for Ouroboros itself through their Assistant (SHEP-78).
FEEDBACK_RULE = ("- Ouroboros itself misbehaving, not your task's own code (a Ouroboros, ouroboros-task, web app or window feature that doesn't work as meant, a Herdr command failing like a bug, the person frustrated with Ouroboros, or a \"Ouroboros feedback:\" line in your reviewer's findings): run the `ouroboros-task feedback` command given at the end of your brief, once per problem, then carry on. It returns at once and your Guide asks the person whether to file it; never file an issue yourself, and put no secrets, private paths or whole logs in it.\n")
WORKER_MD_BEFORE_COMMAND = WORKER_MD_BEFORE_FEEDBACK + FEEDBACK_RULE
# Since the brief's Reviewer line gives the reviewer's whole command: Codex's with --no-daemon (#745).
COMMAND_OLD = "its command `codex --sandbox read-only --ask-for-approval never` or `claude --permission-mode plan` (never"
COMMAND_RULE = ("its command exactly as the Reviewer line gives it (`codex --no-daemon --sandbox read-only …` or "
                "`claude --permission-mode plan …`; never")
WORKER_MD_BEFORE_SUGGEST = WORKER_MD_BEFORE_COMMAND.replace(COMMAND_OLD, COMMAND_RULE)
# Since a reply can end with the person's likely next message (SHEP-186): the chat shows it greyed out in the box.
SUGGEST_RULE = ("- Suggested next message, when your Settings block says \"Suggested next message: on\": end each reply with one line of its own, "
                "last in the reply, holding `<hc suggest=\"…\"/>`: the one short message the person would most likely send next, in their own words, "
                "as a tab-complete would (\"yes, merge it\", \"show me the diff\", \"try again on main\"). One line, under about 60 characters. "
                "Write none when there's no sensible next message, when you ask a multiple-choice question that already has its own cards, or when "
                "the reply is only a notice. Never write it when the Settings block says off. The chat shows it greyed out in the box; its words never show as text.\n")
WORKER_MD_BEFORE_OFTEN = WORKER_MD_BEFORE_SUGGEST + SUGGEST_RULE
# Since a status comes at least every 5 minutes, its time left revised honestly each time (SHEP-214).
OFTEN_OLD = "- Say how it's going: at the start and at each natural step, run the"
OFTEN_RULE = "- Say how it's going: at the start, at each natural step and at least every 5 minutes while you work, run the"
HONEST_OLD = "from your very first status on, and update it at every step as you learn more. A rough guess beats none."
HONEST_RULE = ("from your very first status on. Each time, revise it honestly from how the work is really going (slower than "
               "you thought: say more), never just count it down. A rough guess beats none.")
WORKER_MD_BEFORE_ASK = WORKER_MD_BEFORE_OFTEN.replace(OFTEN_OLD, OFTEN_RULE).replace(HONEST_OLD, HONEST_RULE)
# Since a Ready worker woken by GitHub news asks with its question tool, so the person hears it (#1000).
ASK_OLD = "Anything else: ask the person in one short message. Then run ready again."
ASK_RULE = ("Anything else: ask the person with your CLI's question tool, as below (a question in plain text reaches "
            "nobody while the task is Ready). Then run ready again.")
WORKER_MD_BEFORE_WAIT = WORKER_MD_BEFORE_ASK.replace(ASK_OLD, ASK_RULE)
# Since a helper stuck on a startup dialog is read and answered, not waited on for 20 minutes (#1191), and a Claude
# reviewer runs in don't-ask mode, never plan mode (#1181).
WAIT_OLD = "(again on a timeout, or while it says turn 0: it hadn't started)"
WAIT_RULE = ('(again on a timeout; still at turn 0 after one, `hc read <its name>` to see why: a startup dialog such as "Allow external CLAUDE.md imports?" or "Trust this folder?" waits for an answer, which you give with `hc keys <its name> enter` (or `down enter`), then wait again)')
PLAN_OLD = '`claude --permission-mode plan …`; never'
PLAN_RULE = '`env … claude --permission-mode dontAsk …`; never'
WORKER_MD_BEFORE_LIVE = WORKER_MD_BEFORE_WAIT.replace(WAIT_OLD, WAIT_RULE).replace(PLAN_OLD, PLAN_RULE)
# Since a task's test stopped the live session it ran in (SHEP-323): never the live one, a throwaway session named on
# each command. Ouroboros's guard (guard.py) refuses it too.
LIVE_ANCHOR = "- Run the project's checks before you say you're done.\n"
LIVE_RULE = ("- Never stop, restart, update or reconfigure the live session you run in, or Ouroboros's own service"
             's: no `hc server stop|restart` or `hc update` on it, no systemctl, pkill or kill on herdr-core or Ou'
             'roboros, no `ouroboros install|update` over the live install. A test that needs a herdr-core uses a '
             'throwaway session named on the same command, every time (`HC_SESSION=<throwaway> hc …`: an `export` '
             "from an earlier shell call is gone, and your terminal's own HC_SESSION is the live one), and a throw"
             'away HOME. Your terminal refuses these; never work around it. If the live one really needs it, ask t'
             'he person.\n')
WORKER_MD_BEFORE_CLOCK = WORKER_MD_BEFORE_LIVE.replace(LIVE_ANCHOR, LIVE_ANCHOR + LIVE_RULE)
# Since the time left is worked out from the clock and the agent's own pace, in agent time, not a person's days (SHEP-361).
CLOCK_OLD = ("Each time, revise it honestly from how the work is really going (slower than you thought: say more), never "
             "just count it down. A rough guess beats none.")
CLOCK_RULE = ("Work it out from the clock, not a feeling: run `date +%s` once when you start and keep the number, then read "
              "the clock again at every status. `--done` is the honest share of the whole task finished: steps done out of "
              "all you now see, tests, proof and fixes too, not only the coding. `--left` is your own pace: minutes worked "
              "x (100 - done) / done (worked 12 min, 40% done: about 18m left); adjust only for what you know is different "
              "ahead (a long test run, a wait on checks), and say the likelier, smaller number, never a padded one. Think in "
              "your own working time, minutes and hours, never a person's days or weeks: more than a few hours needs a reason "
              "you can name. Before a few minutes or about 10%, guess from the task's size: a rough guess beats none. Each time, "
              "compare with your last estimate and the clock, and revise it honestly by as much as you were off (slower than "
              "you thought: say more), never just count it down.")
WORKER_MD_BEFORE_ROW = WORKER_MD_BEFORE_CLOCK.replace(CLOCK_OLD, CLOCK_RULE)
# Since a status line fits a phone's task row uncut, as a task's title does: at most ROW_MAX characters (SHEP-370).
ROW_OLD = "with what you're doing now (at most 40 characters; a longer one is cut at a word), how far"
ROW_RULE = ("with what you're doing now (at most 30 characters, so a phone's task row shows it uncut: a few plain words, "
            "\"Running the full tests\", not \"Rebasing onto main, then running the whole test suite\"), how far")
WAIT_ROW_OLD = 'at most 40 characters, e.g. "Needs a go to screenshot the menu")'
WAIT_ROW_RULE = ('at most 30 characters, as it shows uncut on a phone, e.g. "Needs a go for a screenshot", not "Waiting for '
                 'the person to say whether I can take the window")')
WORKER_MD_BEFORE_TESTS = WORKER_MD_BEFORE_ROW.replace(ROW_OLD, ROW_RULE).replace(WAIT_ROW_OLD, WAIT_ROW_RULE)
# Since a task runs targeted tests before ready: the full suite belongs to main (GitHub's run) and the release.
TESTS_OLD = LIVE_ANCHOR
TESTS_RULE = ("- Before you say you're done, run only the tests for what you touched (the test files for its area, plus a "
              "type check or build if your change could break one), not the whole suite: the full suite belongs to main "
              "and the release.\n")
WORKER_MD_BEFORE_DELTA = WORKER_MD_BEFORE_TESTS.replace(TESTS_OLD, TESTS_RULE)
# Since a later review round looks only at what changed since the last reviewed commit, and only must-fix findings
# cost a round (#1116: re-reviews found fresh nits in code a round had passed, and tasks ran past their rounds).
DELTA_OLD = ("Its prompt gives it the brief, the diff against the base branch and ~/.config/herdr-core/templates/reviewer.md, "
             "and asks for its findings as its last message.")
DELTA_RULE = ("Its prompt gives it the brief, the diff, the Must fix level and ~/.config/herdr-core/templates/reviewer.md, and "
              "asks for its findings as its last message, must-fix apart from follow-up. The first round's diff is against the "
              "base branch; a later round's is only what changed since the last reviewed commit (`git diff <it>..HEAD`, with "
              "any merge's conflict resolutions) and that round's findings: code a round passed isn't reviewed again.")
MUST_OLD = "Fix every finding at or above Must fix, commit, and review again; stop once a round finds none at or above it, or after Review rounds."
MUST_RULE = (MUST_OLD + " Only those cost a round: leave a finding below Must fix as a follow-up in your summary, unfixed "
             "(a fix is a change that needs a round of its own).")
WORKER_MD_BEFORE_REPLIES = WORKER_MD_BEFORE_DELTA.replace(DELTA_OLD, DELTA_RULE).replace(MUST_OLD, MUST_RULE)
# Since a reply ends with one to three suggested replies, bubbles above the box sent with a tap (SHEP-186).
REPLIES_RULE = ('- Suggested replies, when your Settings block says "Suggested replies: on": end each reply with one to three lines of their own, last in the reply, each holding `<hc suggest="…"/>`: the messages the person is most likely to send next, best first, in their own words, like the options of a multiple-choice question. Judge them from the whole chat, not only your last message: a question or decision still open, the natural next step, and the person\'s habits (a "status?" they often send after a while). Each short (under about 40 characters, so three fit on a phone), a complete message that makes sense sent as it is, and different in substance from the others. Always at least one, except when you ask a multiple-choice question that already has its own cards, or the reply is a no-reply. Never write them when the Settings block says off. The chat shows them as bubbles above the box, sent with one tap; the lines never show as text. Example, three lines: `<hc suggest="Yes, merge it"/>`, `<hc suggest="Show me the diff first"/>`, `<hc suggest="status?"/>`.\n')
WORKER_MD_BEFORE_OPTIONS = WORKER_MD_BEFORE_REPLIES.replace(SUGGEST_RULE, REPLIES_RULE)
# Since a question with options gets one suggested reply per option, up to five (SHEP-436).
OPTIONS_RULE = ('- Suggested replies, when your Settings block says "Suggested replies: on": end each reply with lines of their own, last in the reply, each holding `<hc suggest="…"/>`: the messages the person is most likely to send next, best first, in their own words. When your message ends with a question that has options (numbered, lettered or listed), give one per real option, up to five, in the order shown, your recommended one first: each a short answer they could send as is ("1, one card per provider", never a bare "1"); leave out "Other" (they type that). A yes/no question gets both answers. Otherwise one to three, judged from the whole chat, not only your last message: a question or decision still open, the natural next step, and the person\'s habits (a "status?" they often send after a while); only one when there is truly one sensible next message. Each short (under about 40 characters), a complete message that makes sense sent as it is, and different in substance from the others. Always at least one, except when you ask a multiple-choice question that already has its own cards, or the reply is a no-reply. Never write them when the Settings block says off. The chat shows them as bubbles above the box, sent with one tap; the lines never show as text. Example, three lines: `<hc suggest="Yes, merge it"/>`, `<hc suggest="Show me the diff first"/>`, `<hc suggest="status?"/>`.\n')
WORKER_MD_BEFORE_LIMIT = WORKER_MD_BEFORE_OPTIONS.replace(REPLIES_RULE, OPTIONS_RULE)
# Since a suggested reply is at most 30 characters, what a phone's bubble holds (SHEP-463).
LIMIT_OLD = 'Each short (under about 40 characters), a complete message that makes sense sent as it is, and different in substance from the others.'
LIMIT_RULE = 'Each at most 30 characters, a hard limit: a phone\'s bubble holds no more, and a much longer one is not shown. Short and still complete, a message that makes sense sent as it is: drop filler ("please", "I think", "go ahead and") and name an option by its key word ("2, the plain list"). Each different in substance from the others.'
WORKER_MD_BEFORE_NOROUND = WORKER_MD_BEFORE_LIMIT.replace(LIMIT_OLD, LIMIT_RULE)
# Since a reviewer that errors or never answers is no round, and Herdr says when one never started or froze (#1439, #1450).
NOROUND_OLD = "then end it with `hc kill <its name>`."
NOROUND_RULE = (NOROUND_OLD + " A reviewer that ends in an error, is cut off or never gives its findings is no round: don't "
                "record it with `reviewed`. Herdr tells you when one never started, froze or failed, and what to do next.")
WORKER_MD_BEFORE_TURN0 = WORKER_MD_BEFORE_NOROUND.replace(NOROUND_OLD, NOROUND_RULE)
# Since hc wait can return at once at turn 0 for a reviewer that is still starting: wait again (#1510).
TURN0_OLD = '(again on a timeout; still at turn 0 after one, `hc read <its name>` to see why:'
TURN0_RULE = ('(again on a timeout, or when it returns at once at turn 0 while `hc read <its name>` shows it still working: i'
              "t hadn't begun its first turn; still at turn 0 after a timeout, `hc read <its name>` to see why:")
WORKER_MD_BEFORE_LIMIT_ROUNDS = WORKER_MD_BEFORE_TURN0.replace(TURN0_OLD, TURN0_RULE)
# Since Review rounds is the number the person asked for (#1557: "at most 1 round" ran 13): later rounds check the fixes,
# and once all are used the agent fixes the last findings and says ready, the last fix unreviewed, said on its card.
ROUNDS_DELTA_OLD = "and that round's findings: code a round passed isn't reviewed again."
ROUNDS_DELTA_RULE = ("and that round's findings, to check each is fixed: code a round passed isn't reviewed again.")
ROUNDS_MUST_OLD = MUST_OLD + " Only those cost a round: leave a finding below Must fix as a follow-up in your summary, unfixed (a fix is a change that needs a round of its own)."
ROUNDS_MUST_RULE = ("Review rounds is the number of rounds the person asked for: never run more. Fix every finding at or above "
                    "Must fix and commit; while rounds are left, review again, and stop once a round finds none at or above it. "
                    "When the rounds are used, fix the last round's must-fix findings, commit and say ready without another "
                    "round, writing plainly in your ready details that the last fix wasn't reviewed again and what it fixed. "
                    "Only findings at or above Must fix get fixed: leave the rest as follow-ups in your summary, unfixed.")
ROUNDS_GATE_OLD = ("Rounds used and your final commit unreviewed: say why in your chat, set your status line to it and end your "
                   "turn; only your Guide can add a round.")
ROUNDS_GATE_RULE = ("Once all rounds are used, `ready` takes your final commit unreviewed. Never ask for or wait on another round: "
                    "only the person adds one.")
WORKER_MD_BEFORE_TRUST = WORKER_MD_BEFORE_LIMIT_ROUNDS.replace(ROUNDS_DELTA_OLD, ROUNDS_DELTA_RULE).replace(
    ROUNDS_MUST_OLD, ROUNDS_MUST_RULE).replace(ROUNDS_GATE_OLD, ROUNDS_GATE_RULE)

TRUST_OLD = 'a startup dialog such as "Allow external CLAUDE.md imports?" or "Trust this folder?" waits for an answer, which you give with `hc keys <its name> enter` (or `down enter`), then wait again'
TRUST_RULE = 'if a startup dialog asks about trust, hooks, imports or sign-in, ask the person to answer in the reviewer terminal, then wait again'
WORKER_MD_BEFORE_STARTUP = WORKER_MD_BEFORE_TRUST.replace(TRUST_OLD, TRUST_RULE)
# A worker can't press keys in its reviewer (launch.helper_hc): the person answers its startup screen themselves.
STARTUP_RULE = ('if it waits on a startup screen (trust, hooks, imports or sign-in), never answer it yourself: tell the person '
                '"Your reviewer is waiting on a startup screen; answer it in its terminal", then wait again')
WORKER_MD_BEFORE_NAME = WORKER_MD_BEFORE_STARTUP.replace(TRUST_RULE, STARTUP_RULE)
# 3.2.27: Ouroboros's own words say Ouroboros, not Herdr (Herdr is the Herdr app's and herdr-core's name)
OUR_NAME = (("one Herdr task", "one Ouroboros task"), ("Herdr task's work", "Ouroboros task's work"),
            ("from Herdr's default", "from Ouroboros's default"), ("Herdr tells you", "Ouroboros tells you"),
            ("a Herdr command or feature failing", "a Ouroboros command or feature failing"),
            ("a Herdr command failing like a bug", "a Ouroboros command failing like a bug"))


def our_name(text):
    for a, b in OUR_NAME:
        text = text.replace(a, b)
    return text


WORKER_MD_BEFORE_LEAKS = our_name(WORKER_MD_BEFORE_NAME)
# Nothing of anyone's own setup in what's committed or shared (AGENTS.md "Nothing personal in what's shared").
LEAKS_OLD = "- Commit as you go, with clear messages. Don't merge,"
LEAKS_RULE = ("- Commit as you go, with clear messages. What you commit or write in a pull request, issue or ticket names no "
              "one's own setup (home paths, hostnames, login names, personal repos or tool config): use repo-relative paths "
              "and made-up examples (`~/dev/shop`, `vm-demo`). Don't merge,")
WORKER_MD_BEFORE_VERIFY = WORKER_MD_BEFORE_LEAKS.replace(LEAKS_OLD, LEAKS_RULE)
# Since `ouroboros-task verify` starts a round's reviewers and verifier and says the rest (L2): the review bullet is one line.
VERIFY_OLD = next(x + "\n" for x in WORKER_MD_BEFORE_VERIFY.splitlines() if x.startswith("- Review, when"))
VERIFY_RULE = '- Review, when the Settings block says Review: on: commit, then run `ouroboros-task verify`, written as the end of your brief writes its commands (a later round: add `--since <the last reviewed commit>`). It starts the round\'s reviewers and a verifier as your helpers, and says how to wait for, read, fix and record the round. Any other helper (research, a second opinion): `hc run --bg --name <your task\'s key, lower case>-helper --label "ouroboros.task=$OUROBOROS_BROWSER_TASK" --label ouroboros.role=helper -- <the Reviewer line\'s command> "<prompt>"`.\n'
WORKER_MD = WORKER_MD_BEFORE_VERIFY.replace(VERIFY_OLD, VERIFY_RULE)

REVIEWER_MD_BEFORE_SUBAGENT = """You review one Herdr task's work before it can merge. Read only: never edit files, commit or push.
- Read the task, then the diff of its branch against its base, and run the project's checks.
- Report each finding with a level: blocker (wrong, breaks something, or unsafe), major (should be fixed before merging), minor (a nit or a later improvement).
- Be concrete: file, line, what is wrong and what to do instead. No praise, no summaries of the diff.
"""
# Since the reviewer is its worker's helper agent in a chat of its own (SHEP-54): its report is its last message.
REVIEWER_MD_BEFORE_FEEDBACK = REVIEWER_MD_BEFORE_SUBAGENT + ("- You run as the worker's helper agent, in a chat people can watch. Your findings are your last message: "
                                             "the worker reads them there. Write them as a plain message, never as a plan to approve, "
                                             "and start no other agents.\n")
# Since agents offer feedback for Ouroboros itself (SHEP-78): a reviewer's goes through its worker.
REVIEWER_FEEDBACK = ("- Ouroboros itself misbehaving while you review (a Herdr command or feature failing like a bug, not the task's code): "
                     "one line in your findings starting \"Ouroboros feedback:\", what happened and what you expected; your worker passes it on.\n")
REVIEWER_MD_BEFORE_SANDBOX = REVIEWER_MD_BEFORE_FEEDBACK + REVIEWER_FEEDBACK
# Since a Codex reviewer's read-only sandbox can't run every check (#840): it says which, and its worker runs them.
REVIEWER_SANDBOX = ("- A check that can't run in a read-only sandbox (Codex's): `herdr-app check` hangs there on the window's "
                    "services and `ouroboros doctor` can't reach the Ouroboros service, as with anything needing the network, a "
                    "window or writes outside the folder. Don't run or wait on those: list them in your findings under \"Not run "
                    "in my sandbox:\", and your worker runs them and checks the output.\n")
REVIEWER_MD_BEFORE_CLAUDE = REVIEWER_MD_BEFORE_SANDBOX + REVIEWER_SANDBOX
# Since a Claude reviewer runs in don't-ask mode, which refuses any command that isn't read-only (#1181).
REVIEWER_MD_BEFORE_PAGES = REVIEWER_MD_BEFORE_CLAUDE.replace("- A check that can't run in a read-only sandbox (Codex's):", "- A check that can't run in a read-only sandbox (Codex's, or Claude's don't-ask mode, which refuses any command that isn't read-only, tests too):")
# Since 3.2 has no Herdr window (no `herdr-app check`): the example is a page that can't be published there.
REVIEWER_MD_BEFORE_DELTA = REVIEWER_MD_BEFORE_PAGES.replace("`herdr-app check` hangs there on the window's services", "`ouroboros-artifact publish` can't write its page there")
# Since a later round reviews only the new change, its findings split into must-fix and follow-up (#1116).
REVIEWER_DELTA_OLD = "- Read the task, then the diff of its branch against its base, and run the project's checks.\n"
REVIEWER_DELTA_RULE = ("- Read the task, then the diff your worker gives you, and run the project's checks. A later round's diff is "
                       "only what changed since the last reviewed commit: review that and what it touches, never again code an "
                       "earlier round passed.\n")
REVIEWER_MUST_OLD = "minor (a nit or a later improvement).\n"
REVIEWER_MUST_RULE = ("minor (a nit or a later improvement). Give them in two lists: \"Must fix:\" those at or above the Must fix "
                      "level your worker names, then \"Follow-up:\" the rest.\n")
REVIEWER_MD_BEFORE_FIXCHECK = REVIEWER_MD_BEFORE_DELTA.replace(REVIEWER_DELTA_OLD, REVIEWER_DELTA_RULE).replace(REVIEWER_MUST_OLD, REVIEWER_MUST_RULE)
# Since a later round checks the fixes rather than hunting anew, and findings must be plausible here (#1557).
REVIEWER_FIXCHECK_OLD = ("A later round's diff is only what changed since the last reviewed commit: review that and what it "
                         "touches, never again code an earlier round passed.\n")
REVIEWER_FIXCHECK_RULE = ("A later round checks the fixes: its diff is only what changed since the last reviewed commit, with "
                          "that round's findings. Say for each finding whether it is fixed, not fixed, or the fix broke "
                          "something it touches; don't start a fresh hunt: anything else you notice is Follow-up, and code an "
                          "earlier round passed isn't reviewed again.\n")
REVIEWER_REAL_OLD = "- Report each finding with a level:"
REVIEWER_REAL_RULE = ("- Report only what could plausibly go wrong in this repo, as its own people, tools and machines use it, "
                      "most important first. Something that needs tampering, a hostile setup or contrived timing is minor at "
                      "most.\n- Report each finding with a level:")
REVIEWER_MD_BEFORE_NAME = REVIEWER_MD_BEFORE_FIXCHECK.replace(REVIEWER_FIXCHECK_OLD, REVIEWER_FIXCHECK_RULE).replace(REVIEWER_REAL_OLD, REVIEWER_REAL_RULE)
REVIEWER_MD_BEFORE_LEAKS = our_name(REVIEWER_MD_BEFORE_NAME)
REVIEWER_LEAKS_OLD = "- Be concrete: file, line,"
REVIEWER_LEAKS_RULE = ("- Someone's own setup in the diff or its commit messages (a home path, hostname, login name, personal "
                       "repo or tool config) is major: name the line.\n- Be concrete: file, line,")
REVIEWER_MD_BEFORE_TRIM = REVIEWER_MD_BEFORE_LEAKS.replace(REVIEWER_LEAKS_OLD, REVIEWER_LEAKS_RULE)
# Within its 300-token budget (docs/ouroboros.md "Budgets").
REVIEWER_MD = """You review one Ouroboros task's work before it merges. Read only: never edit, commit or push.
- Read the task and the diff, and run the checks. A later round's diff is only the fixes: say whether each finding is fixed, not fixed, or broke what it touches; anything new is Follow-up.
- Report what could plausibly go wrong here, most important first; what needs tampering or contrived timing is minor at most.
- Levels: blocker (wrong, breaks something, unsafe), major (fix before merging), minor (a nit). Two lists: "Must fix:" (at or above the Must fix level given), then "Follow-up:".
- Someone's own setup in the diff or commits (home path, hostname, login, personal repo) is major.
- Concrete: file, line, what's wrong, what instead. No praise.
- Your findings are your last message, plain, not a plan; start no agents.
- Ouroboros itself failing like a bug: one "Ouroboros feedback:" line.
- A check your read-only sandbox can't run (writes, network, a window): list it under "Not run in my sandbox:".
"""


# Earlier worker defaults: a file still saying one, unedited, gets today's.
OLD_WORKER_REVIEW = WORKER_MD_BEFORE_NEWS.replace(WORKER_MD_BEFORE_NEWS.split("\n")[4] + "\n", "")
OLD_WORKER_FIRST = "You work on one Herdr task, in your own tab. Stay within the task's scope and folder."
OLD_WORKER_READY = """You work on one Herdr task. Stay within the task's scope and folder.
- Commit as you go, with clear messages. Don't merge, push, rebase shared branches or start other agents unless the task says so.
- If something blocks you or the task is unclear, ask in your chat and wait.
- Run the project's checks before you say you're done.
- When the work is finished, run the `ouroboros-task ready` command given at the end of your brief, with a short summary. That puts the task in Ready for the person, who accepts it. Never mark a task done yourself.
"""
OLD_WORKER_MD = OLD_WORKER_READY.split("- When the work is finished")[0]
OLD_WORKERS = (WORKER_MD_BEFORE_VERIFY, WORKER_MD_BEFORE_LEAKS, WORKER_MD_BEFORE_NAME, WORKER_MD_BEFORE_STARTUP, WORKER_MD_BEFORE_TRUST,WORKER_MD_BEFORE_LIMIT_ROUNDS, WORKER_MD_BEFORE_TURN0, WORKER_MD_BEFORE_NOROUND, WORKER_MD_BEFORE_LIMIT, WORKER_MD_BEFORE_OPTIONS, WORKER_MD_BEFORE_REPLIES, WORKER_MD_BEFORE_DELTA, WORKER_MD_BEFORE_TESTS, WORKER_MD_BEFORE_ROW, WORKER_MD_BEFORE_CLOCK, WORKER_MD_BEFORE_LIVE, WORKER_MD_BEFORE_WAIT, WORKER_MD_BEFORE_ASK, WORKER_MD_BEFORE_OFTEN, WORKER_MD_BEFORE_SUGGEST, WORKER_MD_BEFORE_COMMAND, WORKER_MD_BEFORE_FEEDBACK, WORKER_MD_BEFORE_SUBAGENTS, WORKER_MD_BEFORE_LEFT, WORKER_MD_BEFORE_DETAILS, WORKER_MD_BEFORE_CUT, WORKER_MD_BEFORE_ESTIMATE, WORKER_MD_BEFORE_SUMMARY, WORKER_MD_BEFORE_GATE, WORKER_MD_BEFORE_TEMPLATES, WORKER_MD_BEFORE_NEWS, OLD_WORKER_READY, OLD_WORKER_MD, OLD_WORKER_MD.replace(OLD_WORKER_MD.split("\n")[0], OLD_WORKER_FIRST), OLD_WORKER_REVIEW)


TEMPLATE_HEADS = {
    "worker": "---\nname: worker\ndescription: Works one Ouroboros task through to ready.\ncommand: claude\n---\n",
    "reviewer": "---\nname: reviewer\ndescription: Reviews one Ouroboros task's work read-only before it merges and reports each "
                "finding with a level (blocker, major, minor).\ncommand: claude\n---\n",
}
FRONT = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
# sha256 of every frontmatter Ouroboros released (test_repo walks the git history and holds this list to it): only one of
# these is brought up to date; any other is the person's, and stays
SHIPPED_HEADS = {
    'worker': (
        'e90f84f2f3990e9dbf0c6083614d33ac19b5630668907afae0b884b2ba2a4167',
        'a1c681f6a905aaf2ea1d9c75727f3ac7a84b4ab43a52205951af9a220787a3c3',
        '409e49e86cc747caab7149a157c96a857ebee6d78d44a5258b712da938d9387a',
        '5bb3b7bc4c3d705d3cdc521863d4e649781357e7708f1a08b35fbad168d47da1',
    ),
    'reviewer': (
        'b02b11a057a594e2166e28c8fcc8f35fd5e730b66fbd00da414f428db62ab561',
        '077b6907482f74548d7080e6da318aadd2ab8834eef14a84e637eeb18ed47851',
        '083faa440bec7d8c4c09a5fef6dcec4a97043b54b18af46c08b4bd4d565e1e43',
    ),
}


def guide_instructions():
    """The Guide's words as a new one starts from them: the assistant template (the coordinator one from before the
    rename), else the installed copy; the installer keeps it, so nothing is written here."""
    for p in [os.path.join(TEMPLATES, f"{n}.md") for n in ("assistant", "coordinator")] + [os.path.join(SHARE, "templates", "assistant.md")]:
        try:
            with open(p) as f:
                text = f.read()
        except OSError:
            continue
        text = text.removeprefix("\ufeff")
        m = FRONT.match(text)
        return (text[m.end():] if m else text).strip()
    return ""


def instructions(role):
    """The role's instructions: the words of its herdr-core template (TEMPLATES/<role>.md, which
    `hc templates` lists and the settings window opens for the person to edit), without the
    frontmatter. A missing one is made from the person's old ~/.ouroboros/instructions file, else the
    defaults; an unedited earlier worker default gets today's. "assistant": the Guide's (guide_instructions)."""
    if role == "assistant":
        return guide_instructions()
    path = os.path.join(TEMPLATES, f"{role}.md")
    head = TEMPLATE_HEADS[role]
    try:
        with open(path) as f:
            text = f.read()
        bare = text.removeprefix("\ufeff")   # an editor's byte order mark would hide the frontmatter from FRONT
        m = FRONT.match(bare)
        head, body = (m.group(0), bare[m.end():]) if m else (head, bare)
    except OSError:
        try:
            with open(os.path.join(OLD_INSTRUCTIONS, f"{role}.md")) as f:
                body = f.read()
        except OSError:
            body = None
        text = None
    if body is None or (role == "worker" and body.strip() in [x.strip() for x in OLD_WORKERS]) \
            or (role == "reviewer" and body.strip() in (REVIEWER_MD_BEFORE_SUBAGENT.strip(), REVIEWER_MD_BEFORE_FEEDBACK.strip(),
                                                    REVIEWER_MD_BEFORE_SANDBOX.strip(), REVIEWER_MD_BEFORE_CLAUDE.strip(),
                                                    REVIEWER_MD_BEFORE_PAGES.strip(), REVIEWER_MD_BEFORE_DELTA.strip(),
                                                    REVIEWER_MD_BEFORE_FIXCHECK.strip(), REVIEWER_MD_BEFORE_NAME.strip(),
                                                    REVIEWER_MD_BEFORE_LEAKS.strip(), REVIEWER_MD_BEFORE_TRIM.strip())):
        body = WORKER_MD if role == "worker" else REVIEWER_MD
        if hashlib.sha256(head.encode()).hexdigest() in SHIPPED_HEADS[role]:
            head = TEMPLATE_HEADS[role]   # an old default comes with its old head too: today's text, as released.json lists it
    new = head + body.strip() + "\n"
    if text is None or new.strip() != text.strip():
        try:
            os.makedirs(TEMPLATES, exist_ok=True)
            tmp = os.path.join(TEMPLATES, f".{role}.md.tmp")
            with open(tmp, "w") as f:
                f.write(new)
            os.replace(tmp, path)
        except OSError:
            pass
    return body.strip()
