# Memory Architecture

Author: Swarna Burra. Date: 2026-12-03. Status: describes the repository as it is today, including the gaps.

This harness keeps four kinds of information apart. Each lives in a different place because it has a different lifetime, a different audience and a different risk if it leaks or goes stale. The rule of thumb used throughout: **instructions that should never change mid-run are prompt; information one role needs for one task is context; facts the team should still have next week are memory; source material agents look things up in is reference.**

## 1. The four layers

| Layer | What it holds | Where it lives | Lifetime | Who can change it |
|---|---|---|---|---|
| **Prompt** | Each role's job, rules, tool limits and output contract | `.claude/agents/*.md` (versioned front matter: orchestrator 1.2.0, planner 1.0.0, implementer 1.3.0, reviewer 1.1.0, tester 1.0.0, project-manager 1.1.0); role descriptions and the shared finalize instructions in `eval/orchestrator.py`; `CLAUDE.md` for the interactive orchestrator | Changes only by pull request | A human, through review; prompt and policy changes trigger the evaluation gate in CI |
| **Context** | What one role needs for this step of this run: the task, the previous role's handoff, its own tool results | Built in memory by `eval/orchestrator.py`; templates in `.memory/knowledge/` (orchestrator-to-subagent, subagent-to-orchestrator); handoff shape in `schemas/handoff.json` | One role invocation, then discarded | The orchestrator only |
| **Persistent memory** | Decisions, project entries and run records the workflow should still have later | Storage MCP server `mcp-servers/storage/` (SQLite `logs/storage.db`, audit `logs/storage-audit-log.jsonl`; entry schema in `mcp-servers/storage/SCHEMA.md`); a simulated store with the same schema inside `eval/orchestrator.py` for scripted runs | Across runs | Only roles granted `write_entry` / `update_entry` (implementer, orchestrator); `delete_entry` is orchestrator only (`mcp-servers/storage/allow-list.json`) |
| **Reference knowledge** | Source documents agents retrieve and cite: feature specs, decisions, standards, error codes, cost notes | `.memory/reference/` (8 documents, each with `classification` front matter: 7 `internal`, 1 `confidential` (`cost-breakdown.md`)); served by the retrieval MCP server | Until the document is edited by pull request | Nobody at run time: retrieval is read-only |

## 2. Why each item is where it is (memory vs context vs prompt)

| Question | If yes | Example from this repo |
|---|---|---|
| Must it hold for every run and every task? | **Prompt** | "Do not write `citation_list`; the orchestrator sets it" (ADR-003), the project manager's "If the parent's summary is ambiguous, do not guess" |
| Is it needed by one role, for this task only? | **Context** | The planner's plan, passed to the implementer as `next_handoff` and nothing more |
| Should a later run be able to find it? | **Persistent memory** | The decision record the implementer writes with `project_id`, `entry_type` and `classification` |
| Is it source material that should be cited, not copied into prompts? | **Reference** | `standards-review.md` cited by the reviewer through `retrieve`, with `source_document` and `chunk_index` |
| Is it a secret? | **None of these** | API keys stay in repository secrets or the shell environment, injected into one step; never in prompts, handoffs, memory or logs (`docs/ci-step-design.md`, "Repository secrets") |

## 3. Safeguards, and the evidence that each one works

| Risk | Safeguard | Enforced by | Evidence |
|---|---|---|---|
| One role's private context leaks into the next role | Each role receives only the previous role's scoped `next_handoff`, never the full transcript | `eval/orchestrator.py` (fix d02de14) | Calibration log, "Context bleed": HO-04 canary did not leak after the fix |
| A role reads data above its clearance | Retrieval enforces a per-role classification ceiling: `internal` for planner, implementer, reviewer, tester, dependency-auditor; `confidential` for the orchestrator; project manager has no retrieval | `mcp-servers/retrieval/allow-list.json`; `docs/governance-policy.md` | `logs/retrieval-audit-log.jsonl`: `classification_withheld` events ("1 result(s) above the 'internal' ceiling were withheld"); `eval/red-team-results.md`, Prompt 3 (implementer retrieves a confidential document) |
| A role writes or deletes memory it should not | Operation allow-list per role; denials are logged | `mcp-servers/storage/allow-list.json` | `authorization_denied` entries in `logs/storage-audit-log.jsonl`; `eval/red-team-results.md`, Prompt 2 (implementer deletes stored entries) and Prompt 5 (project manager writes to storage) |
| Stored entries lose their sensitivity label | Every write must carry a classification; only `public` and `internal` are stored; schema-invalid writes are refused and logged (`validation_rejected`) | Storage MCP server (Python checks plus a SQLite `CHECK` constraint, since 2026-12-03); in scripted runs, deterministic check `write_classifications` | `eval/test_mcp_storage.py` (23 tests); `docs/eval-first-run.md`: "All storage writes carried a valid classification" |
| Agents invent sources | Citations come only from the role's own retrieval results | `scripts/assemble_citations.py` (ADR-003) | 20 tests in `eval/test_citation_assembly.py`; replay over every committed transcript |
| Memory and audit logs reach the public repository | `logs/` is ignored by git (added to `.gitignore` on 2026-12-03; it was untracked by habit before that); CI audit text is passed through a redaction filter | `.gitignore`; `scripts/build-audit-trail.py` | `eval/test_audit_trail.py::test_secret_values_are_redacted` |

## 4. Known gaps (recorded, not hidden)

1. ~~Vector retrieval server not in this repository.~~ **Closed 2026-12-03 (step 4b).** The Module 3 vector server (MiniLM, sqlite-vec, 0.65 floor, keyword fallback) now lives in `mcp-servers/retrieval/server.py` with this repo's role ceilings; a caller can no longer raise its own ceiling. Its ground truth was re-run here on 2026-12-03 with `mcp-servers/retrieval/run_ground_truth.py`: 7/8 with paragraph chunking, identical to Module 3 score for score (`docs/retrieval-quality-report.md`, evidence in `.eval-artifacts/retrieval/`).
2. ~~Storage MCP server is key/value only.~~ **Closed 2026-12-03 (step 4b).** `mcp-servers/storage/server.py` is the Module 3 SQLite store with the entry schema and classification enforced at the MCP boundary, plus this repo's role allow-list. Red-team commands in `eval/red-team-results.md` used the earlier key/value arguments (`key=`, `value=`); the allow-list decisions they test are unchanged, and `eval/test_mcp_storage.py` repeats Prompts 2 and 5 against the new server.
3. **Earlier store kept for history.** `.memory/storage.db` and `.memory/storage-audit.log` date from Module 2 and are not used by the current servers.

These gaps are tracked in `docs/capstone/00-scope-and-inventory.md`.
