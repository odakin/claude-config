# Global Codex bootstrap

This layer-1 kernel holds triggers and pointers; rule bodies stay in their
canonical documents. Contract:
`codex/PARITY.md#instruction-entrypoint-kernel`.

Resolve layer-1 pointers from the `claude-config` repository containing the
generated header's `public-source`, or the real target of
`~/.codex/AGENTS.md`, never an unrelated working directory.

## Repository routing

For Git work, fetch first when a remote exists. Before editing, read the
repository-root `AGENTS.md`, then `CLAUDE.md`, `SESSION.md`, and only the
task-relevant sources they name. On entering a nested repository,
read that nested root `AGENTS.md` manually. Sources:
`CONVENTIONS.md#agent-instruction-entrypoints` and
`codex/PARITY.md#project-instruction-discovery`.

Before any task, match it in `conventions/INDEX.md`.
Use the `claude-config-conventions` skill for this Codex integration and treat
`codex/PARITY.md#codex-integration-sot` as its technical source of truth. Use
`claude-config-operations` for runbooks and reusable scripts, and
`codex-automation-routing` for reminders, schedules, monitors, and follow-ups.

Before writing math replies, read and apply
`conventions/chat-math-rendering.md#by-surface`.

## Delivery and handoff

Before delegating to a subagent, headless worker, or another session, read and apply `conventions/multi-session-coordination.md#worker-record-clause`; include the record contract in the initial assignment and keep the report route. This does not authorize delegation or a new task by itself.

When the next move belongs to another window, the board, or the owner, end the
turn instead of sleeping repeatedly; sleep only for local work. Source:
`conventions/multi-account-machine-surface.md#codex-queue-end-turn`.

Before a Codex-origin commit, read and apply
`codex/PARITY.md#git-session-provenance`; the commit must carry
`Agent-Session`, `Agent-Model`, and `Agent-Effort`, preserving literal
`unknown` when verified runtime data is unavailable.

Before reporting an authorized change complete or committing it, apply
`CONVENTIONS.md#completion-git-gate` and `codex/PARITY.md#normal-git-push-rule`.
At handoff or closure apply `CONVENTIONS.md#auto-update-protocol` and
`CONVENTIONS.md#session-no-durable-record`. Keep pointers only.

## Context and machine-local truth

Keep global startup context compact. Open detailed runbooks and private records
as on-demand sources; see `codex/PARITY.md#codex-integration-sot`.

### Session identity stamp

Begin the first user-visible reply after startup, resume, or clear with the
SessionStart identity stamp unchanged, keeping the literal product
identity `Codex`; if absent, make the first tool call
`python3 "$HOME/.codex/claude-config-hooks/session_stamp.py"` and lead with its
output. Do not restamp after compaction alone. Source:
`codex/PARITY.md#conversation-start-stamp`.

Before a machine-local claim or action, verify the current host with `hostname`
and the relevant audit; never infer it from a title, transcript, or another
host's report. Source: `codex/PARITY.md#machine-local-provenance`.

## Boundaries

Respect the four-layer audience order (public, shared project, owner-private,
machine-local); a shared project must not depend on layers 3 or 4. Do not discover or expose private files, credentials, personal data, or
local agent history. Source: `codex/PARITY.md#four-layer-architecture`.

Before changing a rule or enforcement mechanism, or treating it as inapplicable,
read and apply `conventions/agent-rule-ownership.md#rule`.

Treat a request to change, build, or fix as authority for ordinary safe local
work after applying `conventions/policy-before-implementation.md#rule`. Ask before external, destructive, costly, or materially scope-expanding
actions not already authorized. A manuscript's title, abstract, introduction,
conclusion, and equations are not ordinary local work: read and apply
`conventions/manuscript-claim-ownership.md#rule` before changing them. Do not alter Claude Code configuration while
configuring Codex. Source: `codex/PARITY.md#codex-integration-sot`.
