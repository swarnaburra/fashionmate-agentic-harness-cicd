# ADR-006: Keep prompt, context, persistent memory and reference knowledge in four separate layers

## Status
Accepted

## Context

The harness handles four kinds of information with different lifetimes, audiences and leak risks: the rules each role must always follow, what one role needs for one step, facts the team should still have in a later run, and source documents agents look things up in and cite. Before the layout was fixed, they mixed. In the first orchestrated run (2026-11-03) the planner read a memory file outside its brief and the next brief told the implementer to ignore it (`docs/iteration-log.md`, Misfire 3; `docs/reflection-log.md`, entry 5). In calibration, the orchestrator forwarded the full prior session to later roles, and a canary planted in step 1 leaked into the implementer, reviewer and tester (`docs/calibration-log.md`, "Context bleed", run `RUN-20261105-015531`). Stored entries also need a sensitivity label that survives storage, and audit logs and stores may contain project data that must not reach the public repository.

The layout is described in `docs/memory-architecture.md` (2026-12-03), with the rule of thumb: "instructions that should never change mid-run are prompt; information one role needs for one task is context; facts the team should still have next week are memory; source material agents look things up in is reference."

## Decision

Keep four layers with one home each: prompt in versioned files changed only by pull request (`.claude/agents/*.md`, the role descriptions and finalize instructions in `eval/orchestrator.py`, `CLAUDE.md`); context built per role invocation by the orchestrator from the previous role's scoped `next_handoff` only, using the templates in `.memory/knowledge/` and the shape in `schemas/handoff.json`, then discarded; persistent memory in the storage MCP server (`mcp-servers/storage/`, SQLite at `logs/storage.db`, audit at `logs/storage-audit-log.jsonl`), writable only by roles on its allow-list; and reference knowledge as classified markdown in `.memory/reference/`, served read-only by the retrieval MCP server, with `logs/` ignored by git.

## Alternatives considered

- **Pass the full prior session forward as context.** Rejected. This is what produced the context-bleed failure: run `RUN-20261105-015531` reported "planted marker leaked into later subagent(s): ['implementer', 'reviewer', 'tester']" (13/14 checks). After fix d02de14 (handoff carries only the scoped `next_handoff`), the HO-04 holdout canary did not leak (`docs/calibration-log.md`, "Context bleed" and "Calibration Summary: 2026-11-07").
- **Put durable facts into prompts or `CLAUDE.md`.** Rejected. Prompts change only by pull request and apply to every run and every task; a decision recorded during a run would either be lost or require an agent to edit governed files. `mcp/coursetools_server.py` protects `.claude/`, `agents/` and `claude.md` from agent writes for this reason.
- **Copy reference documents into prompts instead of retrieving them.** Rejected. Copied text cannot be cited or filtered by classification. Through retrieval, every result carries `source_document` and `chunk_index`, the role's ceiling withholds `confidential` content (`classification_withheld` in the retrieval audit log; `eval/red-team-results.md`, Prompt 3), and ADR-003 can build `citation_list` from the role's own retrieval results.
- **Keep the Module 2 store in `.memory/` and commit it.** Rejected. `.memory/storage.db` and `.memory/storage-audit.log` date from Module 2 and are not used by the current servers (`docs/memory-architecture.md`, Known gaps, item 3); both are git-ignored. The live store and audit logs live under `logs/`, which `.gitignore` ignores because they may contain project data.
- **Four separate layers.** Preferred, for the reasons in Decision.

## Consequences

Each layer has one owner and one change path. A role sees only its task, the previous role's handoff and its own tool results, which the `context_bleed` check verifies whenever a canary is planted. Persistent writes are schema-bound (`project_id`, `entry_type`, `title`, `content`, `classification`), limited to `public` and `internal` (Python checks plus a SQLite `CHECK` constraint), and audited; deletes are soft, so evidence survives. Reference documents carry `classification` front matter (7 `internal`, 1 `confidential`: `cost-breakdown.md`), and retrieval is read-only at run time. Secrets belong to none of the layers: they stay in repository secrets or the shell environment (`docs/memory-architecture.md`, section 2).

Trade-offs: a role cannot see anything an earlier role knew but did not put in its handoff, so a thin handoff loses information (reflection-log entry 8, still open: the reviewer was not told what the human had already approved at the plan checkpoint). Reference knowledge changes only by pull request, so it can be out of date between edits.

## Open risks

- **Live runs do not use the persistent store.** The harness's live runs use the real retrieval server but a simulated store held in process memory (`_entry_store` in `eval/orchestrator.py`); when a project has no entries it returns a placeholder `fake-001`, which the E2E-06 log shows the planner reading. Nothing written in one run is available to the next, and the simulated delete removes the entry while the real server soft-deletes. Revisit when the harness is pointed at `mcp-servers/storage/server.py`, as was done for retrieval.
- **Context bleed is only checked when a canary is planted.** Only HO-04 plants one; other runs pass `context_bleed` without exercising it (`docs/calibration-log.md`, Near-miss patterns). Revisit if any role's output is found to contain content from outside its handoff, or plant a canary in every live run.
- **Reference corpus staleness.** No check compares the last accepted retrieval ground-truth run with changes to `.memory/reference/` (`docs/calibration-log.md`, Advisory review calibration, PR #23 finding, follow-up not done). Revisit on the next edit to the corpus.
- **Handoffs drop approved decisions.** Reflection-log entry 8 is open: approved plan decisions do not reach the reviewer's brief. Revisit if a reviewer again rejects a change the human approved at `plan_approval`.

## Evidence

- Layout, safeguards and known gaps: `docs/memory-architecture.md`.
- Handoff templates: `.memory/knowledge/handoff-orchestrator-to-subagent.md`, `.memory/knowledge/handoff-subagent-to-orchestrator.md`; handoff shape `schemas/handoff.json`.
- Reference corpus: `.memory/reference/` (8 documents with `classification` front matter).
- Persistent store: `mcp-servers/storage/server.py`, `mcp-servers/storage/SCHEMA.md`, `mcp-servers/storage/allow-list.json`.
- Git exclusion: `.gitignore` (`logs/`, `.memory/storage.db`, `.memory/storage-audit.log`).
- Context-bleed failure and fix: `docs/calibration-log.md`, "Context bleed" (run `RUN-20261105-015531`, fix d02de14); HO-04 result in "Calibration Summary: 2026-11-07".
- Reflections that shaped the layout: `docs/reflection-log.md`, entries 3, 4, 5, 8.
- Simulated store in live runs: `eval/orchestrator.py` (`_entry_store`, `_sim_list_entries`); `.eval-artifacts/runs/capstone/E2E-06.log` (planner reads `fake-001`).
- Classification withholding: `eval/red-team-results.md`, Prompt 3.
