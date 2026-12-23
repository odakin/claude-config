# Codex capability map

This document records the deliberate boundary between the shared
`claude-config` layer and Codex. It is an implementation map, not a claim that
two different products expose identical internals.

## <a id="codex-integration-sot"></a>Source of truth and maintenance

This is the durable layer-1 source of truth for the Codex integration:
architecture, layer placement, installer contract, Hook coverage and limits,
platform scope, and verification. Keep product-specific implementation facts
here rather than restating them in `SESSION.md`, skills, or project
instructions.

The public quickstart command belongs in [README.md](../README.md#use-with-codex)
because a clone user needs it before reading project instructions. The README
is otherwise an entry point to this document. `SESSION.md` holds only the
current implementation state and a pointer here; commit history is `git log`.
Machine-specific install, configuration, and Hook-trust state are layer-4
facts: inspect them with `scripts/audit-codex-integration.sh` instead of
recording them in this repository.

The global bootstrap routes mathematical replies to
[chat-math-rendering.md](../conventions/chat-math-rendering.md#codex-app-katex),
which owns the app's rendering defaults and verified examples. Keep that
surface-specific rule there; do not import Claude's renderer restrictions or
its math Stop hook into Codex.

`scripts/check-codex-integration.py --check` enforces the mechanically
verifiable part of this arrangement in local checks and CI: canonical pointers,
the absence of durable Codex implementation detail in `SESSION.md`, known
superseded capability claims, the Hook adapter contract, and the aggregate
runner/CI/pre-commit trigger wiring. It intentionally does not claim to detect
arbitrary semantic restatements; the thin secondary documents and ordinary
review cover that remaining judgment. The repository's pre-commit hook runs
the same check as an early warning; CI remains the blocking layer.

### Native direct-input evidence for downstream authorization

[`scripts/lib/codex_owner_input.py`](../scripts/lib/codex_owner_input.py) is a
strict read-only compatibility reader for one full native desktop thread id.
On POSIX, it resolves one rollout from the OS account's standard Codex data
root. Callers cannot redirect this evidence lookup through environment values.
It validates matching session metadata, per-item user
provenance, retained message identity and an adjacent native `UserMessage`
receipt. The supported desktop composer receipt has a version-4 UUID client
id; a user role or `provenance=user` alone does not establish authorship.
Repository instructions paired with environment context in the Desktop bootstrap
are recognized by their native provenance before the first composer message.
An environment context that Desktop refreshes later in the window (date, time
zone, sandbox) is recognized the same way; neither record carries authority.
Queue-started turns, tool creation prompts, relay envelopes and known
scheduled heartbeat envelopes provide no owner authority. An agent-created thread can still receive later direct
composer input. Desktop labels such a window, and the windows its user opens,
in the session metadata. A window that another program made through the app
server has no label and returns unknown, also when its user types in it later.
Missing, malformed, conflicting or unsupported records return
unknown. Unreadable directory walks, duplicate rollouts, and changes to
the rollout during a read also return unknown.

This layout and the composer client-id distinction are observed compatibility
assumptions, not a documented or signed identity guarantee. Same-user writes
to local records or arbitrary low-level API calls remain outside this check.
The caller owns designation vocabulary, revocation, liveness, the registration
ledger and the authorization decision; public code contains none of those
owner-specific values. Question-UI envelopes require the earlier native request call id, question index
and exact question text; unread requests, mismatches and duplicate answers are
unknown. Reply objects contain exactly `questionItemId`, `question`, and
`answer`; unknown members or duplicated JSON members are unknown rather than
being silently discarded. A question-UI-origin turn without a recognized
reply envelope is unknown, never ordinary composer evidence. Answers and their
verified agent-authored questions are exposed in separate
fields, so callers can reject ambiguous answers without treating a question
as owner authority. Neither field itself establishes direct designation. Synthetic checks live in
[`codex_owner_input_test.py`](../scripts/lib/codex_owner_input_test.py).

### Fact placement and evidence

Keep each Codex fact in the one home that owns its lifecycle:

| Need | Home |
| --- | --- |
| Clone-user command and the minimum replacement warning | `README.md` / `README.ja.md` |
| Durable architecture, autonomy boundary, layer placement, platform scope, and verification contract | This document |
| Product-neutral requirement that every repository expose a thin root `AGENTS.md` | `CONVENTIONS.md#agent-instruction-entrypoints`; this document owns only Codex discovery mechanics |
| Owner-specific cross-machine bootstrap choice and concise Codex overlay | The owner's private layer-3 record; the public personal-layer template only explains the boundary and required source shape |
| Current, short-lived work state | `SESSION.md`, as a pointer here rather than a second technical record |
| Actual links, configuration, and requested project Git guards on one machine | `scripts/audit-codex-integration.sh` |
| Hook client trust decision | The Codex client on that machine |

“Installed” is not a single claim. The contract checker verifies source and
trigger wiring; fixture and hook tests verify behavior; the aggregate runner
and CI make those tests fire; the audit verifies layer-4 wiring; and the
client trust review is the remaining product-controlled step. Do not collapse
one green layer into evidence for another.

This Codex-specific map applies, without copying Claude implementation, the
shared [SESSION snapshot rule](../CONVENTIONS.md#session-no-durable-record),
[layer-3 boundary](../docs/personal-layer.md), and
[hook-delivery evidence model](../conventions/hook-authoring.md#delivery-audit-method).

### <a id="project-instruction-discovery"></a>Project instruction discovery and the root `AGENTS.md`

Source check: 2026-09-11. The official [Codex `AGENTS.md` documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md) says Codex builds an instruction chain once per run: global `AGENTS.override.md` or `AGENTS.md`, then at most one instruction file per directory from the project root down to the starting working directory. The default project names are `AGENTS.override.md` and `AGENTS.md`; another name such as `CLAUDE.md` is considered only when that machine's `project_doc_fallback_filenames` lists it. A later shell `cd` into a nested repository does not establish that its instructions were added to the already-built chain.

<a id="instruction-size-limit"></a>Source check: 2026-11-28. The same page says Codex skips empty files and stops adding instruction files once their combined size reaches `project_doc_max_bytes` (32 KiB by default). Its troubleshooting list calls this case "Instructions truncated"; it does not say whether a file that crosses the limit is cut short or left out. A repository's `CLAUDE.md` can exceed that limit, and it also holds steps written for Claude Code's own tools (hooks, session tools, messages between sessions). The root `AGENTS.md` is therefore a short entry point that tells the agent to read `CLAUDE.md`, never a copy of `CLAUDE.md` or a symlink to it: either would put the whole text into the discovery chain, where it reaches Codex cut short or not at all, mixed with steps Codex cannot carry out. The caps in [Instruction entry-point kernel](#instruction-entrypoint-kernel) (4 KiB for repository-root entry points, 2 KiB for the workspace and template entry points) keep each entry point far below the default limit and leave room for nested instruction files in the same chain.

Therefore every repository governed by these conventions carries a tracked, non-empty, ordinary root `AGENTS.md`. The product-neutral semantic contract and file ownership are canonical in [`CONVENTIONS.md#agent-instruction-entrypoints`](../CONVENTIONS.md#agent-instruction-entrypoints); shared-project instantiation is in [`conventions/shared-repo.md#agent-entrypoint`](../conventions/shared-repo.md#agent-entrypoint). The file is a thin dispatcher: it requires the agent to read root `CLAUDE.md`, `SESSION.md`, and their task-relevant source-of-truth pointers, while leaving project rules, current state, and decisions in their existing homes. This avoids a second hand-maintained rule corpus while giving Codex a deterministic entry point.

If a task starts in a parent workspace and only later selects a nested repository, the agent must read that repository's root `AGENTS.md` before acting; for sustained work, the task should start with that repository as its project root so native discovery covers it. A machine-local fallback filename is optional convenience, not cross-machine or collaborator evidence. `scripts/setup-codex.sh` must not create or edit layer-2 project files: templates create the entry point during project setup, and `scripts/audit-codex-integration.sh --repo <path>` reports a missing, untracked, symlinked, or incomplete root entry point. A base directory that merely holds repositories is not itself a repository, so no repository entry point covers a task started there. `setup.sh` places a thin `AGENTS.md` at that base directory from `templates/root-AGENTS.md.default` (never a symlink to a repository's entry point, whose relative pointers would not resolve there); it routes to the base `CLAUDE.md` and tells the agent to read the entry point of whichever repository the work is in. `scripts/audit-codex-integration.sh` reports it missing. At write time, the shared pre-commit runners warn (without blocking) in any repository whose index has a root `CLAUDE.md` but no `AGENTS.md` (`scripts/lib/agents-entrypoint-warn.sh`), so a repository created without the entry point is noticed by whoever commits next instead of waiting for someone to remember an audit.

### <a id="instruction-entrypoint-kernel"></a>Instruction entry-point kernel

Discovery loads the selected `AGENTS.md` text; it does not transclude the
target of a Markdown link. A secondary entry point must therefore retain three
things: the trigger, an imperative to read or apply the source, and a stable
source pointer. It must not copy the source's WHAT / WHY / HOW payload. This is
the Codex application of
[`no-duplicate-rules`](../docs/convention-design-principles.md#no-duplicate-rules):
point-of-use firing and a single source of truth are compatible.

Only instructions needed before Codex can safely perform that first read belong
inline in the global bootstrap kernel: source routing, first-reply identity,
machine verification, the privacy boundary, and the authorization boundary.
Repository rules, operational steps, exception lists, and design rationale stay
in their owning documents. The workspace entry point is a dispatcher to the
global and repository sources, not a second copy of either.

`scripts/check-codex-integration.py --check` caps the repository-root and
public global entry points at 4 KiB, and the workspace, shared-project template,
and personal-overlay template entry points at 2 KiB.
`scripts/audit-codex-integration.sh --repo` applies the 4 KiB repository limit
to any inspected project, while `scripts/setup-codex.sh` independently rejects
a selected private overlay above 4 KiB, or above the cap the layer itself declares as an integer in `codex/overlay-max-bytes` (at most 8 KiB; the overlay enters every Codex task, so the declared cap is bounded). These are regrowth backstops, not
targets: a smaller trigger-and-pointer entry point is preferred.

### <a id="session-handoff-contract"></a>Session handoff contract

The semantic procedure is owned by
[the shared update protocol](../CONVENTIONS.md#auto-update-protocol), with
[the no-durable-record boundary](../CONVENTIONS.md#session-no-durable-record).
[Global instructions](HOME-AGENTS.md), [workspace instructions](AGENTS.md),
and the [operations](skills/claude-config-operations/SKILL.md) /
[integration](skills/claude-config-conventions/SKILL.md) skills route to that
same procedure. The global instructions make it a standing instruction for every installed Codex;
`resume_context.py` restores its compact reminder at a SessionStart boundary.
The completion Git gate below also points to it when unresolved repository
state makes a handoff incomplete; it does not classify arbitrary SESSION prose
as a factual ledger.

The SESSION shape gate ([CONVENTIONS.md#session-no-durable-record](../CONVENTIONS.md#session-no-durable-record),
engine `scripts/check-session-shape.py`: dated log sections, commit hashes, message ids, oversized
lines, growth past the line budget) runs inside the shared git pre-commit hook, so it applies to Codex
commits exactly as to Claude's and a human's. Codex has no write-time hook for that gate (the Claude side
has `hooks/session-shape-guard.sh`); the commit gate is the common floor for both agents.

`check-codex-integration.py` requires these entry points to retain the protocol
pointer; hook fixtures verify the emitted reminder. These checks protect the
wiring, not the semantic correctness of a handoff. The agent must read the
result as a fresh session before declaring completion. A clean worktree alone
is not evidence of a usable handoff. Hooks remain supplementary: the global
instruction applies to shell edits and clean commits too.

Use the installer to refresh a managed personal composite after changing the
public entry point, and after editing the personal overlay on the machine where
it was edited (that machine performs no pull, so the post-merge refresh never
runs there); updating the source alone does not refresh an already rendered
composite. The local audit verifies installation, not that another
running session has reread instructions or that a client delivered a hook.

### <a id="wrap-workflow-integration"></a>Selected wrap workflow and worker reports

Every user gets the shared `wrap` skill from [`../skills/wrap/SKILL.md`](../skills/wrap/SKILL.md): `scripts/install-shared-skills.sh --codex-only` links it into the Codex skill directory at the end of `setup-codex.sh` (after the personal-layer step), and the Claude-side wiring script does the same on pull. It never replaces a skill the selected personal layer declares under the same name, a live link to another folder, or a user's own folder; a personal `wrap` reads the shared skill as its procedure source and keeps only personal values ([`../conventions/closing-sweep.md#personal-skill`](../conventions/closing-sweep.md#personal-skill)).

An explicitly selected personal layer may declare `codex/skills.json` with
`{"version":1,"skills":{"wrap":"skill/wrap"}}`. The installer links that existing
folder into the user skill directory; it does not copy the procedure or require
public users to have a private layer. Personal pull refresh and SessionStart
restore missing managed links. Conflicting user files and invalid/escaping source
paths are reported. The integration audit checks the declaration and derived links.
Enabled skills appear in the app's slash selector; `$wrap` and the selected
personal entry-point's natural-language trigger reach the same source.

When the selected closing workflow specifies a model family and effort, both
wrap entry points use the [same-chat model handoff](../conventions/closing-sweep.md#codex-wrap-model).
`codex-app-launch.py wrap-route` checks the executing turn separately from the
thread's saved settings. Desktop supplies the model override on the follow-up.

`codex-wrap-inventory.py` reads only the addressed thread and verified descendants
through app-server `thread/read`. It collects visible messages, tool inputs/results,
recorded file changes and native/hosted subagent links. Worker observations bind
headless reports to turn IDs, observed Claude transcript ranges or exact Stop
report hashes. The exposed `reasoning.summary` field is retained separately from
final reports; absent or malformed summaries are labeled. Raw `content` and
encrypted reasoning are omitted. Unknown formats, ephemeral history,
missing reports and external-session routes remain explicit rather than becoming
zero workers. Board role aliases and token routes are read from actual commands;
the owning workflow performs their synchronized receipt operations.

Native command output is reconciled against repositories resolved from recorded working
directories, file changes and command paths. The matching rules and limits belong only
to [`output_numbers.py`](../scripts/lib/output_numbers.py). Text summary/commands show
🔢 candidates; JSON exposes `number_results`, `number_repos` and the call count
`numbers_not_recorded`. Candidate handling follows the shared
[closing sweep](../conventions/closing-sweep.md#numbers-not-recorded).

`worker_record_context.py` supplies the shared record contract at SubagentStart
and at a Codex-origin headless worker's UserPromptSubmit. The worker recognizes
the inherited `CODEX_THREAD_ID`; a normal session with no distinct parent is left
alone. The parent Bash input is never rewritten or authorized by this adapter.
A narrowly matched app task-creation call without the report contract is returned
to the caller for correction; this does not authorize a task or send a message.
Hosted tool paths may bypass native hooks, so the initial-assignment instruction
remains required and the inventory keeps hosted agent activity visible.

The Claude-side adapter is conditional on the same Codex-origin environment and
records only the corresponding worker's lifecycle. It is an explicitly reviewed
cross-vendor integration, not a way to configure Codex by changing Claude settings.
Missing environment inheritance, disabled/custom hook sources and unsupported
remote history remain coverage limits. `--runtime` also checks worker-hook trust;
source tests or an installed link are not proof of trusted live dispatch. Native
trust review stays with the user. Metadata acknowledged after wrap can expire after
30 days; unread/uncollected observations are retained.

Reusable opt-in probes: `scripts/probe-codex-worker-context.py --run` checks
worker-side context and negative controls with actual CLIs and localhost fixed
responses. `scripts/probe-codex-wrap.py --run --personal-layer <selected-layer>
--board-engine <board.py>` uses a new native session, the canonical typed skill
entry, a native child, report collection, scoped fixture approvals, a Git commit
and push to a local bare remote, and board declaration/release. It passes the
clause in the initial assignment. It tests neither slash-menu rendering nor real
model judgment; automatic hook dispatch is the separate worker-context probe.
Both use synthetic inputs and no external model inference.
`scripts/probe-codex-command-permissions.py --run` separately compares a fixture
prefix deny before and after identical-input, wrapper and environment-assignment
hook responses. It preserves production permissions and reports the observed
version behavior.

### <a id="completion-git-gate-hook"></a>Completion Git gate and Stop forcing function

The product-neutral semantic rule is
[`CONVENTIONS.md#completion-git-gate`](../CONVENTIONS.md#completion-git-gate).
Its general mechanism-design basis is
[`completion-boundary-state-gate`](../docs/convention-design-principles.md#completion-boundary-state-gate).
The global and workspace Codex instructions plus the operations and integration
skills are short firing stubs to that one home; they do not become competing
sources of truth.

`codex/hooks/session_touch.py` is the Codex-specific forcing function. On
`PreToolUse` for `apply_patch` and `Bash`, it records the pre-work Git signature
of repositories resolved from the event cwd, tool workdir, patch targets, and
explicit `cd` / `git -C` paths. It also records a `git commit` command that does
not contain `git push`. At `Stop`, a changed repository is checked for:

- task-created dirty state relative to the recorded baseline;
- fetched-upstream ahead/behind counts;
- a configured upstream when remotes exist; and
- exact equality between local `HEAD` and the branch head returned by live
  `git ls-remote`. One difference is not a duty of the thread: `HEAD` equals its
  tracking ref (a push or fetch set it to a commit the remote had) and the remote
  now answers with another head, because others pushed since. A known `behind`
  count, an undelivered commit and a remote that does not answer still hold the
  turn.

The live query has the whole check's time limit (9.5 s, inside the hook's 12 s:
a hook the client kills reports nothing), and every repository is asked at the
same time, so a remote that hangs takes no time from the others. A query
unanswered after 3 s, or failed, is repeated once on its own connection, because
a shared SSH connection that hangs holds every Git command on it. No answer in
time stays unresolved and the message names the command to run again.

The head comparison is skipped when the upstream is a local non-bare checkout
that has the tracked branch checked out and refuses a push to it (Git's default
`receive.denyCurrentBranch`), because no push can land there; a review copy
cloned from a local working tree is the usual case. Task-created dirt is still
checked. The predicate reads the target repository's state, not a flag the
agent could set, so it is not a way to switch the gate off.

An unresolved state returns the [official Codex Hook](https://learn.chatgpt.com/docs/hooks) Stop output
`{"decision":"block","reason":"..."}`. Codex then receives one automatic
continuation prompt to commit/push/verify or to report a legitimate exception.
`stop_hook_active` limits each turn to one forced continuation. Exact repeated
dirty-state notices and repeat notices for a verified clean, behind-only
secondary worktree can be omitted.

The secondary-worktree case requires an observed `PreToolUse` for literal
Git status, revision, or branch-head inspections. A command's explicit
`workdir` or `git -C` must resolve those inspections to one worktree that
differs from the worktree containing the event's cwd. If the event's cwd is
outside a Git worktree, a read alone does not establish that its target is
secondary. The gate verifies the original cwd worktree on later tool events
and at each Stop. If it changes or cannot be identified, inspection-only
tracking ends. At each Stop, the gate also verifies the inspected worktree,
local HEAD, configured upstream, live branch head, and behind-only
relation against the fetched upstream. The first notice is retained. A later
Stop omits the notice only when those observations still match. An observed
write or other unclassified command that may touch the worktree ends that
inspection-only tracking. Missing or stale evidence, new divergence, and
failed live checks retain their usual diagnostics.

Coverage has five honest limits. Tool hooks can miss specialized execution
paths; a user must trust the current hook definition in the client; arbitrary
shell syntax cannot be resolved perfectly; and a task that mutates a repository
without any matched `PreToolUse` event has no reliable pre-work baseline. The
PostToolUse fallback treats such an observation conservatively. Pre-existing,
unchanged dirty state is not attributed to this task, and repositories with no
remote are left to the documented exception path. Git-side content gates and
the instruction entry points therefore remain authoritative alongside this
turn-end guard. The fifth limit is attribution within a shared checkout, handled as follows.

<a id="completion-gate-attribution"></a>**Attribution.** The hook records when each of the
thread's tool calls ran (a `PreToolUse` opens a call; the next hook event closes it) and, at
`Stop`, narrows those windows with the thread's own rollout (the event's `transcript_path`,
else the rollout named by the session id): a tool call's timestamp to its output's. A call
without an output yet stays open. A call whose output names a process still running (a yielded
exec session) ends at that process's recorded exit, or at a later poll that returned its exit
code; a code cell that outlived its call ends at the `wait` that returned its result; without
either, the call stays open. A `wait` or a poll continues the call that started the work and
opens no window of its own, and a process number can be used again, so only an exit after the
call began ends it. A command
that leaves work running (`&`, `nohup`, `setsid`, `disown`, `launchctl`, `open`, `osascript`,
`screen`, `tmux`, where the shell reads the word: not in a quoted text or a here-document,
unless a shell runs that text or the text starts processes) keeps the window open until the
thread ends. A call opens no window in a repository where it cannot have changed a file:
every tool in it is listed as harmless, and every command is a literal one made only of listed
reading programs and Git commands that leave the working tree alone (`push` and `fetch` among
them). Anything built at run time, and anything not listed, counts as able to write. A
dirty path counts for the
thread when the tracker saw the thread write it, or its ctime (for a deleted path, its parent
directory's) falls inside a window; ctime rather than mtime, because `cp -p`, `mv` and archive
extraction keep an old mtime and nothing a user runs sets ctime back. A path counted only by
time is dropped when another session's transcript names it in a tool call within ten seconds
of its ctime while the thread's own calls do not (read from the end of recently written
transcripts within a time budget; what is not read stays the thread's). It is also dropped when
the other session wrote it through a script: the ctime falls inside one of that session's calls,
that session had already named the file (by full path, or by name in a call made in or about this
repository), and this thread had not. A commit counts when
its `Agent-Session:` trailer names the thread, or it has no such trailer and its committer
time falls inside a window. Other sessions' paths and commits never hold the turn and
nothing about them is shown: the app draws a Stop hook's `systemMessage` as a warning box over
the composer even when the turn ends normally, and an owner read that box as a Git error
(measured). The count is kept in a `.foreign` file beside the thread's state, and old ones
without an owner are listed by
[`scripts/stale-worktree-changes.py`](../scripts/stale-worktree-changes.py). A path the thread
leaves uncommitted is resolved by commit, revert, or a disposition on its current content in
that ledger (`keep`, `handoff`, `revert-ok`), which the gate reads. State written before calls
were recorded keeps the earlier whole-repository comparison. Measured: three windows could not
close for other windows' untracked files and in-progress edits, and each was steered to ask
the owner for an acknowledgement line the owner could not judge. Measured later: results
collected after their command had ended were read as still running and kept windows open for
whole threads, and most background marks were words inside quoted texts.

<a id="completion-gate-acknowledgement-retired"></a>The owner acknowledgement
(`session_touch.py review` and a pasted `git-gate-ack <digest>` line) is retired: `review`
reports that it is retired, and `acknowledge` records nothing and says so; its hook entry is
removed with the next change to `hooks.json` (each change asks the owner to trust the hooks
again). Receipts already stored in a thread's state are still read until the state ends.

The hook records a separate `last_dirty_notice` keyed by the unresolved path
set and the same session, worktree, branch, local day and tracking epoch.
The first dirty notification warns. Later notifications for the same unresolved
files are suppressed regardless of ownership, even when their content, index,
mode or deletion state changes or another write is attempted on those files.
This deliberately omits repeated Stop forcing for new work within that same
unresolved path set too. It establishes neither completion nor owner approval.
The original baseline, acknowledgement receipt and issue predicate remain
unchanged, and Git/live remote checks still run on every Stop.

Full readable snapshots are still sampled and checked for stability during
each verification; their content fingerprints do not form the notification
key. A commit that advances both local and remote heads with the same
unresolved files keeps the existing dirty notification. When a check sees
clean, synchronized repositories, it retires the tracking baselines and
keeps the last dirty notice for that session and day. A new baseline then
applies to the next operation. If the same paths become dirty again, the
previous notification still counts unless the new tracking period recorded
this session writing one of those paths. The first check after
this key format changes may issue one fresh notification. A changed unresolved
path set, worktree, branch, session or local day requires a new warning. Malformed or incomplete receipt scopes, invalid
receipt dates, malformed or unreadable baselines, unreadable state, tracker
races, and remote or publication-state problems remain loud. Eligibility
validates records without repairing them or changing the acknowledgement
predicate. Repeated dirty notifications are decided per repository. A Git
error in one repository does not repeat another repository's notification.
The same repository's publication issues still warn on every verification.
The dirty detail can be suppressed on repeats in that state, with a fresh
dirty detail when entering or leaving the state. The dirty count measures
unacknowledged paths, and the count of tracked write attempts is reported
separately. The rest of the paths have unverified ownership.
Same-day notice history is kept for clean or temporarily untracked
repositories while another repository is still being checked.
The hook can identify a clean submodule checked out at a different commit
from the parent's index. It warns on a new checkout mismatch and suppresses
its repeats. A snapshot with a mismatched submodule remains ineligible
for an acknowledgement receipt. Staged gitlink changes, dirty submodule contents, and unreadable
snapshots still warn. No write-attempt notification generation is maintained. This only
suppresses newly generated duplicate output; it cannot retract an old Hook
prompt already generated and later redisplayed by the client.

[`session_touch.test.py`](hooks/session_touch.test.py) exercises the receipt and
notification-state regressions on isolated Git data.
`codex-hooks.test.sh` supplies negative controls for dirty completion,
commit-only/ahead completion, a later separate push, and behind state. The
integration checker preserves the firing stubs and Hook wiring; the machine
audit verifies the installed links and completion-gate implementation. These
tests prove adapter behavior, not client delivery or trust on every frontend.

### Context-budget discipline

The global instruction entry points stay compact. Detailed public runbooks and
the owner-private corpus are task-specific, on-demand sources: inspect only
the relevant source, using targeted searches and bounded excerpts rather than
loading broad document trees or verbose command output into a session.

Automatic context compaction is product-controlled. The installer does not set
a compaction threshold or any undocumented setting intended to control one.
Do not infer such a control from local runtime files or from API-specific
features; record a supported product control here only after it is documented
and verified. Runtime diagnostics are layer-4 observations, not evidence that
they caused a particular compaction pattern. Their diagnosis and repair belong
in the applicable private task ledger as a layer-4 maintenance record, never
in a public `SESSION.md`.

### <a id="context-capacity-diagnosis"></a>Context-capacity diagnosis

Do not collapse advertised model/API capacity, the product/client-selected
window, billing or credit policy, a run's reported usable window, the observed
compaction trigger, and post-compaction recovery quality into one number. The
general measurement and matched-run comparison protocol is canonical in
[context-capacity evidence layers](../docs/convention-design-principles.md#context-capacity-evidence-layers).

For Codex investigations, prefer official product documentation over live
runtime or server reports, and prefer those reports over bundled client
catalog metadata. A clean numerical ratio is a hypothesis, not a supported
backend contract. An API pricing cutoff does not by itself document the
ChatGPT-authenticated Codex default window or Codex credit policy. Record the
surface, authentication and billing route, client version, model,
instruction/tool prefix, usage events, and recovery result in the private case
ledger. Until a configuration field's product semantics are documented and
verified, keep them as an unresolved question rather than turning local
metadata into a durable prescription.

The official
[Codex configuration reference](https://learn.chatgpt.com/ja-JP/docs/config-file/config-reference)
defines `total` as counting the full active context and `body_after_prefix` as
counting only growth after the carried-over compaction-window prefix. This
resolves the scope definition; it does not establish the first-compaction
default, make the original startup prefix free, or prove that a larger manual
window is supported by the selected backend.

#### <a id="long-context-opt-in"></a>Long-context opt-in: published guidance and verification boundary

Source check: 2026-09-06. The [official model documentation](https://learn.chatgpt.com/docs/models#configure-your-default-local-model)
states that the ChatGPT desktop app, Codex CLI, and IDE extension use the same
`config.toml`. Switching from macOS desktop to CLI is not a prerequisite in the
published configuration procedure.

Tibo (@thsottiaux) published a [GPT-5.6 Sol configuration recipe](https://x.com/thsottiaux/status/2089082893804896524)
and a [follow-up announcing ChatGPT-account support](https://x.com/thsottiaux/status/2089143488696705077)
on 2026-08-16/17 (timezone-dependent). Both original posts were read directly
in a browser. The follow-up says the feature previously required API keys and
was enabled for ChatGPT accounts too. This is first-party announcement evidence,
not a backend-capacity measurement or a per-account credit specification.

The published recipe puts these keys at the top level of `~/.codex/config.toml`,
before section headers, then restarts the client and starts a new task:

```toml
model = "gpt-5.6-sol"
model_context_window = 1000000
model_auto_compact_token_limit = 900000
```

The [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
defines the selected window and compaction threshold separately. The announcement
explains the smaller default as a performance/cost choice. Keep this recipe
scoped to the named model and recheck the sources before applying it to another
model, client version, or authentication route. The installer does not enable it.

A requested budget, an accepted client/backend ceiling, the reported effective
window, and the actual compaction point remain separate measurements. A `1M`
setting is not proof that a run receives one million usable input tokens.
Verify the new task's reported window and actual behavior after an authorized
configuration change. When available, compare the same task's usage event
`token_count.info.model_context_window` with its session-turn diagnostics
`full_context_window_limit`, `auto_compact_scope_limit`, and
`auto_compact_limit_scope`. These distinguish the runtime-reported window and
resolved compaction threshold from the requested configuration. A reported
threshold is not an observed compaction event, and a numerical match with model
metadata does not by itself prove the internal capping algorithm. Keep exact
host/task observations in the owner's investigation record.

Do not copy API long-context price multipliers into a
ChatGPT Codex credit claim: the exact credit conversion remains unestablished
by these sources. Larger context also does not guarantee better recovery or
output quality. This source check did not run a long-context experiment.

When diagnosing early compaction, inventory the active context by ownership:
product-owned system/developer and built-in-tool prefix, user-controlled global
and project instructions, optional tool/MCP schemas, and accumulated turn/tool
output. Reduce the controllable always-on inputs through pointers, task-specific
reads, scoped tools, and bounded output, then remeasure with marginal A/B runs.
This can recover usable budget; it does not establish or change the
product-selected context window. Treat any inaccessible product prefix as an
explicit comparison confounder rather than assigning its cost to `SESSION.md`
or an instruction file by elimination.

**Hand-off specs from Claude to Codex.** When a Claude session hands a long
derivation or generation task to a Codex session, the spec must use the receiver's verified
effective window (conservatively the default if untested) and allow for automatic compaction: minimise the read set
and require step-wise durable commits, per
[`conventions/output-cap-death-loop.md#context-compaction-loss`](../conventions/output-cap-death-loop.md#context-compaction-loss).
A cross-vendor worker also tends to promote its findings into shared sources of
truth by default; say "no promotion, proposals go in results" explicitly and let
the requester promote after receipt
([`conventions/physics-verification-cycle.md#campaign-tooling`](../conventions/physics-verification-cycle.md#campaign-tooling) H).

## Active Codex integration

The public source lives in this layer-1 repository: `codex/HOME-AGENTS.md`,
`codex/AGENTS.md`, the three skills, the hook implementation, and `hooks.json`.
`scripts/setup-codex.sh` is an explicit **layer-4 installer**. Its default
mode creates seven managed links below the user's Codex locations:

- `~/.codex/AGENTS.md` — the local global-instruction entry point;
- `~/Documents/Codex/AGENTS.md` — a local Codex-workspace entry point;
- the three skills below `~/.codex/skills/`;
- `~/.codex/claude-config-hooks` — the local link to the public hook code;
- `~/.codex/hooks.json` — the local Hook configuration link.

The links make the layer-4 installation consume versioned layer-1 source.
That lower-to-upper dependency is valid; the paths, trust decisions, and
whether the links exist are still machine-local layer-4 facts.

An owner who explicitly passes `--personal-layer <path>` may replace only the
global `~/.codex/AGENTS.md` link with a mode-`0600`, generated layer-4
composite. It concatenates the public `codex/HOME-AGENTS.md` with the
selected layer-3 `<path>/codex/AGENTS.md`; the latter is deliberately a short
Codex-specific trigger-and-pointer overlay of at most 4 KiB, not the owner's
full `CLAUDE.md`. The other six
managed links stay unchanged. The marker `.claude-personal-layer` and
non-empty overlay are required, but the installer never searches for a
personal layer: choosing its path is an explicit owner action.

The generated file is local state, not a tracked copy. The installer writes a
personal-layer `post-merge.d` refresh extension only when it can safely use
the existing managed dispatcher, so personal-layer `git pull` refreshes an
already selected composite. A public-layer pull does the same once the
current `setup.sh`-generated post-merge hook is installed. If a user-managed
`post-merge` cannot be chained safely, installation still preserves it and
the audit reports the unavailable automatic refresh. The refresh command
never creates a new binding or discovers a layer.

Before mutating anything, the default installer mode preflights every managed
target. A user-managed conflict therefore leaves no partial links, migration,
or configuration update behind; `--replace` is the explicit opt-in that backs
up and replaces conflicts.

A fresh clone does **not** write to the cloner's `~/.codex`. To enable the
integration on that machine, the cloner explicitly runs the installer. Later
`git pull` updates the layer-1 sources selected by ordinary links; an opted-in
composite refreshes after personal-layer pulls, and after public pulls once the
current `setup.sh` post-merge hook is installed. This installer does
not create or alter a consuming project's layer-2 settings.

The installer can also set Codex's top-level `model_reasoning_effort`,
`approval_policy = "on-request"`, and `sandbox_mode = "workspace-write"`.
That enables ordinary, in-scope local work without weakening safeguards for
external, destructive, costly, or out-of-scope actions.

### <a id="normal-git-push-rule"></a>Opt-in normal Git push rule

Keep `approval_policy = "on-request"` and the workspace sandbox. A user whose
own Git workflow already grants standing authorization for normal delivery may
run `python3 scripts/setup-codex-git-push.py --install`. It installs the
managed user-layer rule
`~/.codex/rules/claude-config-git-push.rules`, allowing direct default-branch
pushes (`git push origin main` / `git push origin master`) and the equivalent
detached-worktree refspecs (`git push origin HEAD:main` /
`git push origin HEAD:master`, including full
`HEAD:refs/heads/...` spellings) without a prompt. The remote and destination
branch remain fixed; changing only the source spelling to `HEAD` does not widen
the publication target. Common force, delete, mirror, prune, all-branch, and
tag-publishing forms remain `decision = "prompt"`.

For an authorized delivery, set the shell tool's working directory to the
verified repository. Check the effective push URL(s), destination ref and
outgoing changes against the owner's workflow. On local `main` tracking the
authorized `origin/main`, commit first, then run `git push origin main` in the
very next call, as the whole command; use the corresponding spelling above for
another supported default branch or a detached HEAD. Write `git -C <absolute
repository path>` on each `git add` and `git commit`: their hook is not given the
shell tool's working directory and stops them without it (measured). The rule matches the whole
command only: a chain that ends with the push, a push with another option
(`-q`), a bare `git push` and `git -C <repo> push` do not match it. They run
inside the sandbox, which has no network, or go to the approval reviewer, which
can refuse them as an unannounced change of the default branch. Measured: in
threads that cannot ask for approval, the push alone arrived every time, and a
chained push almost never did. Do not end the turn between the commit and the
push; the completion gate holds a commit that was not delivered. If tool approval
is required, identify the standing grant, verified destination and outgoing
changes in the request. A denial remains binding under the runtime's approval
process: a refused chain is not split afterwards to get its push through; report
it and ask the owner. After an authorized push,
verify the live branch head under the [shared delivery rule](../CONVENTIONS.md#completion-git-gate).

The installer also removes only the exact UI-generated `git push origin main` /
`master` allow lines from user-layer `default.rules` after the managed rule is
installed. Those lines are superseded derived wiring; unrelated user rules and
path-specific `git -C` rules are preserved. `--check` reports the exact legacy
lines as stale so each machine converges on the managed source.

This uses the official experimental
[`prefix_rule` mechanism](https://learn.chatgpt.com/docs/agent-configuration/rules):
rules load at startup, `allow` runs a matching command outside the sandbox
without prompting, and the most restrictive matching decision wins. Verify the
installed rule with `--check` and `codex execpolicy check`, then start a
fresh task. The rule is an execution permission, not authorization by itself:
the user's owning workflow must grant the push, and repository pre-commit,
commit-message, provenance, dirty/ahead/behind, and live-remote gates remain
authoritative. Destructive or scope-expanding Git pushes still require explicit
approval.

## <a id="git-session-provenance"></a>Git session provenance

New AI-origin commits use one vendor-neutral trailer block:

```text
Agent-Session: codex:<native-session-id>
Agent-Model: <active-runtime-model-id>
Agent-Effort: <effective-effort-or-unknown>
```

Claude uses the same keys with the `claude:` namespace. Existing
`Claude-Session:` commits remain valid legacy history; the hook preserves them
when the old message is carried through amend, rebase, or cherry-pick, and does
not add a second carrier. `git commit --amend -m` replaces the whole message;
when Git does not pass the original commit id to the hook, the amending session
becomes the new carrier. These
fields identify the transport session and inference configuration, not the
human or machine that made a judgment. Host, account, project content, and
transcript text never enter the trailer.

The [official Codex Hook contract](https://learn.chatgpt.com/docs/hooks)
(checked 2026-09-11) supplies `session_id` and the active `model` to command
hooks. It does not document an effective reasoning-effort field. The stable
public [Codex environment-variable list](https://learn.chatgpt.com/docs/config-file/environment-variables)
(checked 2026-09-11) does not include `CODEX_SESSION_ID` or `CODEX_THREAD_ID`.
Accordingly, the lifecycle adapter caches hook-supplied model metadata at
`SessionStart`, `UserPromptSubmit`, and `PreToolUse(Bash)` in machine-local
Codex state; the Git hook accepts an explicit
`CLAUDE_CONFIG_AGENT_SESSION`, `CLAUDE_CONFIG_AGENT_MODEL`, and
`CLAUDE_CONFIG_AGENT_EFFORT`, and treats the observed
`CODEX_SESSION_ID` / `CODEX_THREAD_ID` shell variables only as fail-open
compatibility probes. If the hook cache is absent, the Git hook reads only the
local Codex `threads` row whose id exactly matches the current session and
schema-probes the metadata columns before use. This read-only compatibility path
does not inspect transcript content and fails safely if the local state schema
changes.

The active model is expected because the official hook contract supplies it,
but hook delivery and local state can still both be unavailable. If neither
source resolves the model, the Git hook writes `Agent-Model: unknown`, emits a
warning, and allows the commit to continue. A configured default must not be
presented as the run's effective value. This is field-wise: one unavailable
field does not suppress the known fields in the same provenance record, and a
degraded provenance annotation does not invalidate the underlying commit. The
general record-design rule is
[`required-field-fabrication`](../docs/convention-design-principles.md#required-field-fabrication).
The placement of resolution precedence in one shared owner follows the
[`shared-field-resolver`](../docs/convention-design-principles.md#shared-field-resolver)
rule.

`scripts/setup-codex.sh --repo <path>` installs the Git hook in exact,
repeatable repositories. `--repo-root <path>` explicitly selects that
directory plus its immediate child repositories; it does not recurse or scan
the user's machine. A child symlink or child whose resolved Git top-level lies
outside the selected root is skipped; select it explicitly with `--repo` if
intended. The input path and the resolved Git top-level are separate trust
boundaries; the general rule is
[`post-resolution-scope-revalidation`](../docs/convention-design-principles.md#post-resolution-scope-revalidation).
All selected hooks are preflighted before any mutation. A
user-managed `prepare-commit-msg` makes default mode refuse the whole install;
`--replace` preserves a timestamped backup. Cloning alone still changes
nothing. `scripts/audit-codex-integration.sh --repo <path>` checks the installed
stub separately from lifecycle-Hook trust. Trust is required for the primary
automatic model cache, while the Git hook and exact-session local-state
fallback remain the commit-path mechanism.

Live dogfood on 2026-09-11 produced commit `08f0f6d` with a valid Codex session
but `Agent-Model: unknown`. The same task's exact local thread row contained
the active model, and the official hook contract also guaranteed that field.
This proved that model `unknown` was usually a transport failure rather than
the expected healthy state, and motivated the prompt-time cache, local-state
fallback, and explicit warning above. It did not prove that transport failure
is impossible, so the warning does not block the commit. A fresh task is still
required to verify live
`UserPromptSubmit` delivery; direct fixtures verify the logic in the current
task.

The repository opt-out is `git config agent.sessionTrailer false`; the legacy
`claude.sessionTrailer` and `codex.sessionTrailer` keys are also honored (the
trailer's own contract lives in
[`multi-session-coordination.md#session-provenance-trailer`](../conventions/multi-session-coordination.md#session-provenance-trailer);
this section only records the Codex side). The
hook remains fail-open. Missing active-model metadata becomes an explicit
`unknown` plus warning rather than a commit blocker. Therefore a missing
trailer is not proof of a human-only commit: it can also mean absent repository
wiring or an unsupported runtime, which the audit must distinguish.

### <a id="session-provenance-implementation"></a>Implementation and verification map

| Responsibility | Owning source |
| --- | --- |
| Hook event wiring | [`codex/hooks/hooks.json`](hooks/hooks.json) |
| Shared validation, precedence, cache, and exact-session fallback | [`scripts/session_provenance_cache.py`](../scripts/session_provenance_cache.py) |
| Thin lifecycle cache adapter | [`codex/hooks/session_provenance.py`](hooks/session_provenance.py) |
| Conversation stamp and SessionStart context | [`codex/hooks/session_stamp.py`](hooks/session_stamp.py), [`codex/hooks/resume_context.py`](hooks/resume_context.py) |
| Git trailer transaction | [`scripts/prepare-commit-msg-session.sh`](../scripts/prepare-commit-msg-session.sh) |
| Repository and machine-local wiring | [`scripts/install-session-trailer.sh`](../scripts/install-session-trailer.sh), [`scripts/setup-codex.sh`](../scripts/setup-codex.sh) |
| Installed-state and source-contract audits | [`scripts/audit-codex-integration.sh`](../scripts/audit-codex-integration.sh), [`scripts/check-codex-integration.py`](../scripts/check-codex-integration.py) |
| Completion-state baseline, live-remote comparison, and turn-end continuation | [`codex/hooks/session_touch.py`](hooks/session_touch.py), wired by [`codex/hooks/hooks.json`](hooks/hooks.json) |
| Behavioral regression | [`codex/hooks/codex-hooks.test.sh`](hooks/codex-hooks.test.sh), [`scripts/prepare-commit-msg-session.test.sh`](../scripts/prepare-commit-msg-session.test.sh), [`scripts/setup-codex.test.sh`](../scripts/setup-codex.test.sh), [`scripts/run-all-checks.sh`](../scripts/run-all-checks.sh) |

## Platform scope

The Codex installer is intentionally POSIX-oriented: it uses Bash, Python, and
symlinks. Native Windows support for `scripts/setup-codex.sh` is currently
unsupported and unvalidated. A contribution adding it must provide a
platform-appropriate installer and tests, retain default-refuse behavior, and
preserve the no-`~/.claude`-writes boundary.

This limitation applies only to the Codex installer. The repository's existing
Windows bootstrap for Claude Code remains supported and unaffected.

## <a id="external-browser-lifecycle"></a>External-browser lifecycle and recovery

Source check: 2026-09-15. The official
[ChatGPT browser-extension guide](https://learn.chatgpt.com/docs/chrome-extension)
supports Chrome, Edge, Brave, Opera, and Vivaldi, tells the user to select the
browser in a ChatGPT Work or Codex chat, and requires the browser profile where
the extension is installed. The external browser is therefore a user-selected,
profile-bound live context; it is not a disposable implementation detail of the
agent. Use the in-app browser for an isolated ChatGPT-owned profile instead.

The product-neutral source of truth is
[`recovery-state-transition`](../docs/convention-design-principles.md#recovery-state-transition),
with the operational diagnosis in
[`debugging-discipline.md#recovery-state-dispatch`](../conventions/debugging-discipline.md#recovery-state-dispatch).
Apply it to Codex external-browser recovery as follows:

- connected and healthy: reuse the selected extension-backed browser; do not launch;
- browser running but extension transport unavailable: retry the lightweight
  connection once, then repair or surface the transport/profile mismatch;
- browser stopped: after the applicable user-permission boundary, launch the
  selected profile once and retry the connection;
- browser running under the wrong profile: ask the user to select the profile
  where the extension is enabled; do not force a parallel process over the same
  user-data directory; and
- process or connection state unknown: report the failed probe rather than
  treating unknown as stopped.

On macOS, a sandboxed process-list probe may itself be unavailable. Treat its
nonzero result as unknown and use an independent application inventory or the
Chromium `SingletonLock` PID before deciding to launch. A direct headless launch
of another process from the same GUI browser bundle can abort during macOS
application registration, before profile isolation takes effect. A deterministic
helper running inside the Codex seatbelt must therefore refuse that GUI launch;
the caller can use an approved unsandboxed execution path or another non-running
browser when rendering genuinely requires a standalone browser process.

A forced fresh process can have a legitimate narrow purpose: macOS launch
arguments such as a profile selector may only reach a newly created process.
That purpose does not override the observed live state. A correct implementation
branches before launch, preserves a healthy singleton, and uses an independently
isolated profile/storage root only when a true parallel instance is required.
Retries must be bounded and must not accumulate windows, tabs, processes, crash
reports, or notifications.

Bundled plugin caches and their version-specific launch scripts are layer-4
runtime state. A local edit that removes a force-new-instance flag is a reversible
mitigation for the affected build, not the durable implementation and not an
installer responsibility. Resolve the actual tool-service path from the live
trusted-service configuration: the native extension host and the agent-facing
browser service may point at different cache trees with same-named scripts. Keep
a backup, verify the generated command, expect an application/plugin update to
replace the cache, and use the product feedback path for an upstream fix. Do not
teach `scripts/setup-codex.sh` to patch a vendor cache.

## Four-layer architecture

Codex follows the same audience order as the shared configuration:

| Layer | Audience | Codex handling |
| --- | --- | --- |
| 1. Common conventions | public/shared | This repository's generic instructions, skills, hook code, templates, and runbooks. |
| 2. Shared project | project collaborators | That project's own committed instructions and artifacts. It may use layer-1 material, but must be self-contained and must not depend on a personal or machine-local path. |
| 3. Personal layer | owner across machines | The owner's private, cross-machine preferences, concise Codex overlay, and bootstrap record. Codex never discovers it. Only an explicit owner-selected installer invocation can materialize its short overlay in layer 4. |
| 4. Local state | one machine | `~/.codex` configuration, links, Hook trust, local session state, and machine facts. It is not committed to a shared project. |

Layers are defined by **audience**, not by distribution mechanism: layer 2 is
the shared project's own content (conventions, data, manuscripts), and layer 3
is the owner's private preference and rule content — not a "mechanical
install/sync layer". The installer and symlink machinery only materializes a
layer on a machine; that wiring is a layer-4 local fact, not a layer itself.

Layer 2 and layer 3 are intentionally different audiences: layer 2 is shared
with the project's collaborators; layer 3 is private to one owner but synced
across that owner's machines. An owner may record the per-machine Codex
bootstrap procedure in layer 3, but the actual `~/.codex` links and trust stay
in layer 4. No layer-2 project is made to depend on this local installation.

This prevents a private personal layer from silently entering a
collaborator-visible project context. The selected global composite is local
to the owner's Codex home and never makes a layer-2 project depend on layer 3.
An explicit, user-scoped task may use layer-3 data, but must preserve the
boundary when it writes to a layer-2 or layer-1 repository.

Run `scripts/audit-codex-integration.sh` to inspect this installation. Add one
or more `--repo <path>` arguments to inspect the applicable Git-side gates in
specific repositories. The audit is read-only.

## Shared operational capabilities

The following are agent-independent assets. Codex uses them directly through
the operations skill; they are not copied into a second, drifting source tree.

- `CONVENTIONS.md`, `SESSION.md`, project instruction files, and the on-demand
  runbooks indexed by `conventions/README.md`.
- Document, PDF, spreadsheet, presentation, LaTeX, research, web, and macOS
  operating procedures, together with their reusable scripts under `scripts/`.
- Git-side protections: the LaTeX/conflict pre-commit guard and, for a
  repository explicitly marked public, the file-body and commit-message leak
  gates. These run independently of whichever coding agent made the change.
- Scheduled or recurring work where Codex offers its own task automation. The
  convention still applies; its execution mechanism is Codex automation rather
  than a Claude-specific routine trigger.

## <a id="native-automation-routing"></a>Native automation routing

Codex automation is not one mechanism. Select the firing surface by the event
that must wake the work and by the execution locus it needs:

| Need | Native route | Context and locus |
| --- | --- | --- |
| Remind, re-check, monitor, or follow up in this task | **Heartbeat attached to the current task** | Returns to the same task and can use its existing context. This is the default for conversational follow-ups. |
| Independent repeated project work | **Standalone cron automation** | Starts a separate run against one saved project. Use a worktree for Git repositories by default and local execution for non-Git projects. |
| Deterministic local script with no model judgment | **launchd / cron / platform scheduler** | Runs on the selected machine without model tokens. The generic locus rule remains [`scheduled-tasks.md#execution-locus-selection`](../conventions/scheduled-tasks.md#execution-locus-selection). |
| Deterministic Codex tool or session event | **Codex lifecycle Hook** | Fires on the supported lifecycle event; it is not a clock or an inbox watcher. |
| Gmail, Slack, or GitHub activity | **ChatGPT Web/Mobile event trigger**, where available | Event triggers are configured on Web/Mobile, not Desktop/CLI/IDE, and cannot be combined with a time schedule. Periodic polling is a distinct, explicitly chosen fallback. |

The current official product guide is
[Scheduled tasks in Codex](https://learn.chatgpt.com/docs/automations). Verify
it before relying on a product-availability fact: supported surfaces and
trigger types can change independently of this repository.

### Automation construction contract

1. **Deduplicate first.** Inspect the existing local automation definitions,
   identify a match by purpose and target, and update it rather than creating a
   second scheduler for the same obligation. Preserve fields outside the
   user's requested change.
2. **Use the native management surface.** Create, view, update, pause, or delete
   automations through the Codex app automation tool. Do not hand-edit its
   machine-local files, invent a cron workaround for a same-task heartbeat, or
   present raw recurrence syntax to the user.
3. **Write a replayable prompt.** Name the scope and evidence sources, the
   success/report condition, the unchanged-state behavior, the stop condition,
   and the conditions that require user input. A standalone run must not depend
   on an unstated earlier conversation.
4. **Keep authority explicit.** Read-only checks and drafts may run unattended.
   Sending, publishing, deleting, purchasing, or another consequential
   external write requires the applicable authority at execution time unless
   the user explicitly authorized that exact recurring action.
5. **Make inactivity visible.** Report the human-readable schedule, target,
   notification policy, and stop behavior after creation. If the requested
   trigger is unavailable on the current surface, say that it was not installed
   and point to the supported surface; do not let an inert configuration look
   active.

### Creation-state and schedule semantics

The management surface distinguishes **proposal** from **activation**.
`suggested_create` renders a user-facing proposal card; that card alone is not
evidence that an automation is registered. Claim activation only after the
native create/update result supplies an automation identifier and active
status. Later health is a separate claim established by a run record or
heartbeat. This is the product-specific application of
[`activation-evidence-ladder`](../docs/convention-design-principles.md#activation-evidence-ladder).

For a heartbeat that resumes an external create/send workflow, inspect both
the automation state and the destination-side object or receipt. Composer
availability proves that the product permits creation; it does not prove that
the object was never created. Search for the existing topic, message, or
record before asking to create a duplicate, and use its URL or identifier plus
read-back content as completion evidence.

An immediate heartbeat create may reject an explicit timezone-anchored start
date because the app owns local-wall-clock conversion. When that happens,
either use the supported suggestion flow and report it as awaiting acceptance,
or express an equivalent unambiguous native schedule without the rejected
anchor. Never silently shift the requested wall-clock time. One-shot follow-up
semantics must be visible in both the human-readable report and the replayed
prompt's stop condition.

The route selection itself follows the product-neutral five-axis rule in
[`automation-trigger-routing`](../docs/convention-design-principles.md#automation-trigger-routing):
wake event, model judgment, context continuity, execution locus, and authority.

For local projects, the selected computer and Codex app must be available when
the task runs. A task that only needs a hosted service should not be made
machine-dependent without reason. Keep notification policy in automation
metadata rather than in the replayed prompt.

## Native lifecycle hooks

### <a id="mail-approval-boundary"></a>Mail approval and runtime boundary

An owner-selected mail skill may route Codex to an existing account gateway and
the generic [reviewed reply transaction](../conventions/gmail-sending.md#reviewed-reply-bundle).
Keep account paths, style guides, and receipts in their owning private/local
layers. No copied Claude settings or credentials are needed.

The reusable installer is `scripts/codex_mail_install.py`, with explicit
`--skill` and `--helper` paths; private installers are thin bindings. Its scope
is the mail skill link, launcher, send rule and receipt directory, separate from
the global integration installer's managed targets. Runtime selection/audit
semantics belong to [bound command runtimes](../conventions/shell-env.md#bound-command-runtime).

A distinct `send` subcommand lets a locally installed Codex
[`prefix_rule` with `decision = "prompt"`](https://learn.chatgpt.com/docs/agent-configuration/rules)
cover the canonical command prefix without matching read/preview commands.
Rules load at startup; file installation does not prove live loading or a
visible approval dialog. They govern matching commands outside the sandbox,
not arbitrary Python code or every tool path. Verify with `codex execpolicy
check`; never grant broad allow rules or bypass sandbox permissions for mail.

The [official Hook contract](https://learn.chatgpt.com/ja-JP/docs/hooks)
(checked 2026-09-06) does **not** support `PreToolUse`'s
`permissionDecision: "ask"`: it reports a failed hook and continues the tool.
Do not transplant that Claude mechanism into Codex. Explicit send approval
remains primary; fingerprints check integrity and execution rules provide a
product-controlled backstop. Neither proves human intent.

### Recorded internal checks

The optional [internal launch hook](hooks/delegation_visibility.py) applies when the
selected Codex home contains `recorded-internal-checks.on`. It checks native
`spawn_agent` before dispatch. A same-turn request made with the board's
`--surface agent` route binds the generated handoff to the requesting thread.
The parent sends that handoff as the tool's entire message. Work that owns a
deliverable follows the visible worker route.

In a repository without its own board, the check can use a UTF-8 file under the
repository root. The file initially contains the full message. Its first four
lines are `Codex same-turn project check.`, `Record: <repo-relative path>`,
`Parent session: <native id>`, and `Reason: <same-turn purpose>`, followed by
the instructions. The parent adds the finding after the tool returns.

The hook checks the presence, parent and contents of the record. The
[delegation rule](../conventions/multi-session-coordination.md#self-closing-delegate)
still controls which work qualifies. Test native dispatch with the selected
app build and with a denied and an allowed control. Hosted tool paths require
their own coverage test. Trust for a new hook is reviewed by the user.

### Managed lifecycle subset

Codex provides `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`,
and `Stop` hooks among its lifecycle events. This integration maps only the
high-signal, product-neutral subset:

| Codex event | Managed behavior | Boundary |
| --- | --- | --- |
| `PreToolUse(apply_patch)` | Blocks Tier-A structural leak patterns while editing a repository marked public, and records the completion-gate baseline for resolved patch targets. | Git pre-commit and commit-message gates remain authoritative for all write paths; completion behavior is owned by [`#completion-git-gate-hook`](#completion-git-gate-hook). |
| `SessionStart` | Restores a compact reminder to read the active project instructions and `SESSION.md`, constructs the conversation-start identity stamp, and caches hook-supplied session/model provenance. | It reads only current hook input and local runtime facts; it does not discover personal-layer data or session history. The reminder and the stamp are left out of a window started in a [sealed review sandbox](../conventions/hook-authoring.md#sealed-sandbox-quiet). |
| `UserPromptSubmit` | Refreshes the active model cache before every user turn, including after a model change. On the first prompt of a session only, re-injects the identity stamp as `additionalContext` (see [`#conversation-start-stamp`](#conversation-start-stamp)). | The cache step emits no output and stores only validated session/model metadata; the stamp step fires once per session and stays silent outside the workspace root. |
| `PreToolUse(Bash)` | Refreshes the machine-local session/model provenance cache and records a Git baseline for completion-gate targets. | It neither authorizes nor rewrites the command; the detailed state predicate is owned by [`#completion-git-gate-hook`](#completion-git-gate-hook). |
| `PreToolUse(apply_patch)` + `PreToolUse(Bash)` (rules and manuscript claims) | Protects agent-governance documents, enforcement configuration and declared gate implementations as well as manuscript claims; rejects recognized literal Git hook-suppression commands. Rule changes require the owner's words bound to the exact candidate. Approval-source parsing strips known generated blocks and excludes leading tag-shaped messages by default; question UI answers and explicitly human-origin Claude pasted input are retained. | Generic predicate = [`agent-rule-guard.py`](../scripts/agent-rule-guard.py); existing [`manuscript-claim-guard.py`](../scripts/manuscript-claim-guard.py) dispatches it with the manuscript predicate. Normative owner = [`agent-rule-ownership.md#rule`](../conventions/agent-rule-ownership.md#rule); domain owner = [`manuscript-claim-ownership.md#rule`](../conventions/manuscript-claim-ownership.md#rule). Existing hook names and trust definitions stay compatible. Uses `deny`, including inspection failure. |
| `PostToolUse(apply_patch)` + `Stop` | Provides a conservative tracking fallback, then blocks one turn-end continuation when task-created dirt or local/live-remote head drift remains. At the first `Stop` of a session, also records (observe) or sends back once (block) a first turn whose replies never led with the identity stamp. | It never commits or pushes automatically; `stop_hook_active`, client trust, path resolution, and specialized execution paths bound enforcement as documented in [`#completion-git-gate-hook`](#completion-git-gate-hook). The stamp check reads only the current session's rollout and is evaluated once per session. |

The Desktop Bash hook input was observed to retain the task `cwd` while
omitting `exec_command.workdir` (only `tool_input.command` arrived). The guard
must not infer the actual repository from that task directory. For Codex Bash
calls without an explicit, nonempty absolute `tool_input.workdir`, write each
Git add/commit invocation as `git -C /absolute/repository ...`; unresolved calls
fail as inspection unavailable. A standalone `cd` is not accepted as proof,
because flattened shell tokens cannot prove its control flow or subshell scope.
Claude's event-cwd contract is unchanged. Nonmutating add/commit dry-runs remain
allowed. This boundary is tested separately from hook trust and installation.

Persisted trust can be checked with `scripts/audit-codex-integration.sh --runtime`
(or [`audit-codex-hook-runtime.py`](../scripts/audit-codex-hook-runtime.py) directly).
The runtime audit requires trusted, enabled Bash/apply_patch pre-tool guards and the reporting Stop guard; `missing` names any absent or untrusted surface. Any other hook of this bundle that the machine has not trusted yet (a hook added or changed since the last `/hooks`) is named in `pending_trust`, and the surface line asks for `/hooks` on that machine until it is trusted; when none of the bundle's hooks is configured, the audit says to install with `scripts/setup-codex.sh` before trusting.
Select the Desktop executable with `--codex` when inspecting that runtime. `--codex auto` prefers a running app executable, then current and legacy application bundles, then PATH; the report includes the selected path and version and warns when PATH may identify a different runtime. Dashboard and scheduled checks refresh a machine-local observation with `--cache`; SessionStart uses only `--read-cache --surface` and starts no app-server. Missing, invalid or older-than-two-day observations are visible warnings; a fresh ready app observation is silent.

<a id="restore-hook-trust"></a>Hook trust is stored under `[hooks.state]` in the user's `config.toml` and is bound to the hook definition hash; changing a definition in `hooks.json` can invalidate its trust. To restore it, the user starts the app-bundled executable selected by the audit in a terminal, then uses the startup trust dialog or `/hooks` and the trust-all action. A PATH executable may be a different version. Re-run the audit and check that the required Bash, patch and Stop surfaces are trusted; this verifies persisted configuration, not live dispatch. Agents only read this state and never write trust settings or invoke a trust RPC. The
helper creates no model task and writes no trust decision. It always labels
live dispatch `not_tested`: a fresh server's trusted configuration does not
prove that an existing task has reloaded it. Complete verification uses actual
synthetic tool calls which must reject a prohibited edit and allow a benign
control, following the [general procedure](../conventions/agent-rule-ownership.md#operation).

This subset intentionally does **not** import owner-private deadline ledgers or
their SessionStart horizon output. Therefore, a reminder being visible in
Claude hooks does not establish reminder coverage in Codex. Time-based human
delivery must use a native Codex automation when judgment or thread continuity
is required, or a product-independent OS scheduler when the check is
deterministic and local. For local OS notifications, select the execution locus
per recipient rather than placing the job behind a shared singleton host gate
([scheduled-tasks.md#per-recipient-notification-locus](../conventions/scheduled-tasks.md#per-recipient-notification-locus)).

The managed hook-code inventory is
[`pre_tool_policy.py`](hooks/pre_tool_policy.py),
[`resume_context.py`](hooks/resume_context.py),
[`session_provenance.py`](hooks/session_provenance.py),
[`session_stamp.py`](hooks/session_stamp.py),
[`first_prompt_stamp.py`](hooks/first_prompt_stamp.py),
[`first_turn_stamp_check.py`](hooks/first_turn_stamp_check.py),
[`manuscript_claim_guard.py`](hooks/manuscript_claim_guard.py),
[`board_surface.py`](hooks/board_surface.py),
[`board_worker_model.py`](hooks/board_worker_model.py),
[`parent_wrap_observe.py`](hooks/parent_wrap_observe.py),
[`session_touch.py`](hooks/session_touch.py), and
[`worker_record_context.py`](hooks/worker_record_context.py); its regression suite is
[`codex-hooks.test.sh`](hooks/codex-hooks.test.sh).

`parent_wrap_observe.py` runs at Stop and at a resumed SessionStart. Inside the
workspace, and outside a sealed (`# Isolated`) directory, it asks
[`codex-thread-close.py`](../scripts/codex-thread-close.py) `parent <thread> --json`
over the owner-audience boards which accepted workers of this thread are kept
open only by a missing or stale wrap, and names up to five of them (Stop as
`systemMessage`, SessionStart as `additionalContext`). It only reports: it
dispatches nothing and is silent when no board, no worker or no such worker is
found, or when the checker fails.

`board_surface.py` is the SessionStart adapter of the board engine's
`board-session-start.py` (layer 1, cloned next to this repository): on the
local checkouts and only inside the workspace, it passes the board's
actionable threads on as `additionalContext`; it is silent when the engine is
absent or nothing waits. Reading the board is otherwise only an instruction.

`board_worker_model.py` runs at UserPromptSubmit. It calls `check_prompt` in
[`codex-app-launch.py`](../scripts/codex-app-launch.py): a prompt entered
directly into a board worker's thread is blocked when the active model or
effort is not the one the board's launch record asks for, or cannot be read.
A standalone wrap command and its hand-off prompt pass.

## <a id="machine-local-provenance"></a>Machine-local provenance

### <a id="conversation-start-stamp"></a>Conversation-start identity stamp

The first user-visible reply after `startup`, `resume`, or `clear` begins with
one exact, single-line, best-effort stamp:

```text
🖥 <host> · Codex <surface|surface unknown> · account unknown · session <id8|unknown> · model <slug|unknown> · effort <level|unknown>
```

`Codex` is the fixed product identity of this integration, not best-effort
runtime metadata. It is always printed literally. An unavailable runtime field
may become `unknown`, but the product identity must not disappear with it.

The SessionStart adapter builds the remaining fields from the local hook
process hostname and the official Hook `session_id` / `model` fields. Effective
effort is used only when supplied at runtime or recovered from the session
provenance cache.
Surface is `desktop` only when the current process exposes the observed Codex
app-tools pipe; that variable is not a stable public contract, so its absence
is `surface unknown`, not an inference of CLI. The official Hook schema has no
account or surface field, and the stable public environment-variable list has
no current-account identity field. Therefore account remains literal
`account unknown` until a separately verified Codex-native account probe
exists. Claude CLI authentication or a configured default must never fill it.
Known host, surface, session, or model fields remain visible when another
field is unknown; the stamp is not an all-or-nothing record.

[`codex/hooks/session_stamp.py`](hooks/session_stamp.py) is the deterministic
fallback when lifecycle context was not delivered. It uses the same
exact-session, read-only local-state resolver after the primary hook cache, so
a valid local Codex task does not lose its active model merely because context
injection was missed. Global instructions require it as the first tool call
and require its output to lead the first reply unchanged. A compaction boundary
restores work context but does not restamp. Hook installation and model-visible
delivery remain separate evidence; a new task after trust review is the
end-to-end activation test.

Two more adapters reuse the Claude-side logic in
[`scripts/first_reply_stamp.py`](../scripts/first_reply_stamp.py), so both
products apply one predicate. [`first_prompt_stamp.py`](hooks/first_prompt_stamp.py)
re-injects the same stamp right after the first user prompt, where it is closer
to the first reply than the SessionStart context. [`first_turn_stamp_check.py`](hooks/first_turn_stamp_check.py)
runs at the first `Stop` and checks whether any reply in that turn led with the
stamp, reading the event's `transcript_path` when supplied, otherwise the
session's own rollout located by session id; `last_assistant_message` is also
counted when supplied. Sub-agent rollouts are skipped. Its mode (`observe`
records only, `block` sends one continuation) is shared with Claude through
`DEFAULT_STOP_MODE` and `FIRST_REPLY_STAMP_STOP`. The workspace-root scope, the
opt-out, and the measured failure pattern that motivated both steps are in
[`multi-account-machine-surface.md#first-reply-stamp-mechanism`](../conventions/multi-account-machine-surface.md#first-reply-stamp-mechanism).
Their behavior is fixture-tested. Live delivery was observed in a fresh CLI task
(`codex exec`, CLI 0.159.2) after trust review on 2026-10-07: the SessionStart and
UserPromptSubmit contexts reached the model, the reply led with the stamp, and the
Stop hooks ran. Desktop delivery has not been observed.

The SessionStart reminder obtains the short hostname only from the current
hook process. A session title, a prior message, or an audit/report from another
host is an observation, not proof of this machine's state. Before claiming or
acting on a machine-local fact, verify it locally with `hostname` and the
relevant audit; state the checked host, time, and scope in the conclusion.
This is a runtime guard, not durable session state and not a source of
personal-layer discovery.

When that conclusion lands on a public surface (a public repo's file,
commit message, or issue), write the host as an attribute ("the laptop",
"the MacBook-side machine"), not the hostname literal — machine names often
embed personal names, and the literal belongs in the owner's private layer.

The executable tests cover each supported public-leak category, allowlisted and
removed patch text, private-repository pass-through, default-refuse installer
atomicity, session/model cache behavior, Claude/Codex/unknown Git trailer
paths, and dirty-worktree nudge de-duplication/reset. They run through the
repository's aggregate local checks and CI.

Codex requires review and trust for changed user hooks. Treat an installed
`hooks.json` as configured, not as verified active, until the client has
accepted that trust review. The audit reports installation state only.

## <a id="cross-session-reach"></a>Reaching other sessions on one machine

Source check: 2026-10-07, Codex CLI 0.159.2, one machine. A Codex session has
no SendMessage. The rules and tools are in
[`multi-account-machine-surface.md#codex-peers`](../conventions/multi-account-machine-surface.md#codex-peers)
and the board engine contract (`ai-collaboration` `board/CONTRACT.md#codex-reach`):

- **To a Codex thread**: `codex queue --thread <thread id> --message <text>`
  queues a user message. A thread loaded in a running client received it as a
  new turn right after its current turn; a one-shot `codex exec` then exits and
  interrupts that turn; a thread open nowhere kept the message queued. The
  board's posting commands print this command when the next actor is a Codex
  thread on the machine.
- **From a Codex thread to a Claude session**: there is no direct path. The
  Codex session posts to the board; the Claude counterpart is woken by its own
  background `watch` of the thread.
- **Liveness and metadata** come from the thread writer locks a process holds
  open (`lsof` on `<CODEX_HOME>/thread-writer-locks/`) and the local state
  database, read-only ([`scripts/lib/codex_threads.py`](../scripts/lib/codex_threads.py)).
  Both are undocumented local layout: a reader that cannot read them reports
  unknown, never "not live".
- **Sandbox boundary**: inside `workspace-write`, the board's `--sync` and every
  post need the network, and `codex queue` writes the Codex state database;
  both fail until the command is approved to run outside the sandbox. Whether to
  allow those exact commands by a `prefix_rule` is the owner's decision; this
  repository installs none. Read-only tools work inside the sandbox.

## Deliberate non-equivalences

The following Claude-only mechanisms are intentionally not copied or emulated
as hidden background processes:

- Claude-specific memory guards and its account-discovery mechanism, because
  their target paths and account state belong to Claude rather than Codex.
  Codex has the narrower best-effort conversation stamp above and reports its
  missing account honestly;
- Claude Desktop shell-snapshot repair, folder-picker pinning, and the
  Claude.app PTY workaround;
- Claude settings, MCP server definitions, credentials, account state, and
  personal-memory files.

Do not copy credentials or private personal-layer data from Claude into Codex.
Connect an equivalent Codex integration only when the user explicitly scopes
the account and data that it may access.

Hooks are a guardrail rather than a complete enforcement boundary: hosted tools
and some specialised tool paths are not observable. This is why the
agent-independent Git-side protections remain in place.

Keeping these boundaries explicit protects existing Claude users: the Codex
installer never runs `setup.sh` and never writes below `~/.claude/`.
