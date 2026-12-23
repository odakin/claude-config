---
name: claude-config-operations
description: Route a Codex task to the relevant shared claude-config convention or reusable script. Use for document automation, Git safeguards, research workflows, web or macOS operations, scheduled work, and other tasks covered by claude-config; not for unrelated ordinary code changes.
---

# claude-config operations for Codex

Use this skill to access the shared operational knowledge base without copying
its runbooks into Codex-specific instructions. Resolve the containing
`claude-config` repository from this skill's symlink; its root is three
directories above this file.

## Route before acting

Read the applicable high-level safety and workflow rules in `CONVENTIONS.md`.
Then read `conventions/INDEX.md` to its end (one line per runbook: when to read
it; it fits in one read) and load only the runbook whose line matches the task.
When no line matches, search `conventions/README.md`, which lists every trigger
and a summary, for the task's own words. Do not bulk-load the convention
directory.

Use the existing reusable scripts from `scripts/` when the selected runbook
identifies one. Preserve their validation or render-and-inspect steps; a
successful command alone does not establish a correct visual artifact.

## Four-layer boundary

Keep the audience order intact: layer 1 common conventions, layer 2 shared
project, layer 3 owner-private cross-machine information, and layer 4
machine-local state. A layer may structurally depend only on the same or a
wider-audience layer. In particular, never make a shared-project artifact
depend on a personal-layer file, owner-specific path, credential, or local
agent state.

The Codex integration installs machine-local layer-4 links to public layer-1
source. It does not create a layer-2 project configuration or discover a
personal layer. An explicit owner-selected installation may generate an L4
composite from a concise layer-3 `codex/AGENTS.md` overlay; it never imports
the full Claude personal corpus. If a task needs owner-private data, require
the user to place that specific data in scope and keep it out of layer-1/2
outputs.

For Codex-specific layer placement, Hook coverage, platform scope, or
installation behavior, read `codex/PARITY.md#codex-integration-sot` rather
than relying on a secondary summary.

## Common routes

- **Current work, resuming, Git, reviews, or public safety:** `CONVENTIONS.md`,
  the repository instruction file, `SESSION.md`, and the relevant Git scripts.
  Use `scripts/audit-codex-integration.sh --repo <path>` to inspect existing
  agent-independent Git guards without changing them. For an authorized change
  task, `CONVENTIONS.md#completion-git-gate` fires after validation and before
  the completion report; it requires explicit dirty/ahead/behind and live
  remote-head verification.
- **PDF, DOCX, XLSX, PPTX, forms, or print artifacts:** the office and PDF
  runbooks indexed in `conventions/INDEX.md`, plus Codex's corresponding
  document, spreadsheet, presentation, or PDF capabilities.
- **LaTeX, papers, talks, research data, or scientific computing:** route from
  the index to the relevant research runbook and use the established project
  validation workflow.
- **Email:** load the sending and research-mail runbooks as applicable, and
  the owner's explicitly selected style rules before drafting. Follow the
  [shared mail procedure](references/mail-workflow.md) with the selected account
  binding. A preview is not a send.
- **Web, browser, Dropbox, Discord, GitHub, or other accounts:** load
  the relevant runbook first. Never copy Claude MCP credentials or account
  configuration into Codex; request an explicitly scoped Codex connection when
  one is needed.
- **Recurring work:** invoke the `codex-automation-routing` skill. It owns the
  choice among same-task heartbeats, standalone project schedules,
  deterministic local schedulers, lifecycle Hooks, and Web/Mobile app-event
  triggers. Claude routines and account-bound automation do not carry over.

## Boundaries

Codex has native lifecycle hooks, but use the Codex schema and verify their
trust state; never reuse Claude hook configuration or scripts directly.
Hooks are a guardrail, not complete coverage of hosted or specialised tool
paths, so keep project instructions and Git-side gates in force. Do not run
`setup.sh` or write to `~/.claude/` as part of Codex setup or task execution.

## Session handoff

For session closure, knowledge placement, or resume preparation, follow
`CONVENTIONS.md#auto-update-protocol` and
`CONVENTIONS.md#session-no-durable-record` in the containing repository.
Codex entry points and their regression checks are owned by
`codex/PARITY.md#session-handoff-contract`; do not restate the procedure here.
