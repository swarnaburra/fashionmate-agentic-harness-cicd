# ADR-008: Scope each subagent with a code-enforced tool grant and route between roles with deterministic gates

## Status
Accepted

## Context

The workflow runs five roles in a fixed order (planner, implementer, reviewer, tester, project manager), each with one job. Two questions need a recorded answer: what each role is allowed to do, and what decides the next step after a role returns.

Scoping: the grant of record is `docs/routing-and-tool-grant-map.json`, mirrored in `GRANT_MAP` in `eval/orchestrator.py`. In Module 3 the grant map decided only which tool schemas a role was shown. The over-broad grant cycle showed that a wrong map is invisible to the `tool_grants` check, which passed while the implementer deleted an entry (`docs/calibration-log.md`, "Over-broad tool grant (lab cycle)", run `RUN-20261107-054128`, fix 034729f). In the first live five-role run, E2E-01, the planner wrote implementation, review and test sections, and the implementer wrote `review`, `test-report` and `ticket-status` entries (4 writes, 1 `validation_rejected`); `execute_tool` ran any tool name the model emitted without checking `GRANT_MAP`, and only the $0.30 cost cap stopped the run (`docs/calibration-log.md`, "2026-12-05: Live end-to-end runs E2E-01 to E2E-05").

Routing: `CLAUDE.md` states the branching rules (loop back to the implementer if the reviewer reports more than three issues or the tester reports a failing test; halt and escalate if the same phase fails its gate twice in a row). In E2E-05 the tester found 2 defects and the project manager set the ticket to Needs Work, but the pipeline ran once: the rules were instructions with nothing in the harness to apply them. ADR-002 already moved path-based routing to code.

## Decision

Scope every role in code and route between roles with deterministic gates: a role is shown only the tool schemas in its `GRANT_MAP` entry, and `execute_tool` refuses and audits (`authorization_denied`) any call outside `granted_tools(role)` before a handler runs; each role's prompt in `_ROLE_DESCRIPTIONS` states its boundary (the planner plans only; the implementer writes only `decision` entries and does not review, test or set status); after the reviewer and the tester, `review_gate` and `test_gate` check the structured output, a failing gate loops back to the implementer with the report and re-runs the phase, a phase that fails `MAX_GATE_FAILURES = 2` times in a row halts and escalates, a reviewer passes with at most `REVIEW_ISSUE_LIMIT = 3` rejected sections, a tester passes only if every `test_results` item is `pass`, and a phase that returns no checkable verdict halts without a loop-back; and a role whose final JSON block is missing gets one same-role format repair call before its gate runs.

## Alternatives considered

- **Scope by prompt and by the offered tool schemas only.** Rejected. E2E-01 is the evidence: the planner's and implementer's prompts did not state a boundary, `execute_tool` did not check the grant, and the implementer wrote three entry types that belong to other roles. Only the cost cap stopped the run, at $0.3347. After the grant gate, the entry-type scope (ADR-007) and the boundary prompts (PR #25), the implementer made exactly one `write_entry` (`decision`) in E2E-04 and in E2E-05.
- **Trust the `tool_grants` check alone.** Rejected. In `RUN-20261107-054128` `tool_grants` passed while the implementer performed `delete_entry`, because the map itself was wrong; only the independent `forbidden_operations` check caught it (13/14). The grant is now enforced at call time and the map is checked against `docs/governance-policy.md` by `eval/test_policy.py`.
- **Let the orchestrator model decide whether to loop back.** Rejected. The branching rules are a lookup over structured fields (`review_items`, `test_results`), the same reasoning ADR-002 applied to path routing; E2E-05 showed that an instruction alone was not applied.
- **Loop back to the implementer whenever a gate fails, including when the tester gives no verdict.** Rejected after E2E-06. The loop-back ran live: the reviewer approved all 10 sections, the tester's final JSON was cut off and contained no `test_results`, the harness looped back to the implementer, and the re-run tester's JSON was cut off again, so the run halted after two gate failures at 29 model calls, 160,243 tokens and an estimated $0.6942 (`.eval-artifacts/runs/capstone/E2E-06.json`). The implementer could not fix a tester's formatting. The fix: `max_tokens_per_call` raised from 2048 to 4096 (`eval/run_controls.py`), one same-role format repair call, and a no-verdict result halts without a loop-back (`NO_EVIDENCE` in `eval/orchestrator.py`; `eval/test_loop_back.py`).
- **Count any issue, of any severity, toward the loop-back limit.** Kept for now, not preferred. Reflection-log entry 7 (open) records that four non-high issues forced a full rework round and proposes looping only on a high issue or more than one medium; the gate still follows the `CLAUDE.md` rule of more than three rejected sections.
- **Code-enforced grants plus deterministic gates.** Preferred, for the reasons in Decision.

## Consequences

A model that ignores its prompt is stopped at the call, and the attempt is audited instead of executed. Routing follows the written rules exactly and is unit-tested without credit (`eval/test_loop_back.py`: loop-back then pass, halt after two failures, no-verdict halt without blaming the implementer, single repair attempt, reviewer at three versus four issues). Every gate result is a transcript event (`type: gate`) and every loop-back and halt is a run-control event, so a reader can see why the run went where it did. A tester with a cut-off reply no longer costs an implementer re-run.

Costs: loop-backs add model calls. E2E-05 (no loop) cost $0.5394 in 24 calls; E2E-06 (one loop-back) reached $0.6942 in 29 calls before halting. The format repair adds at most one call per role.

## Open risks

- **The E2E-06 fix is shown live only partly.** After the 4096-token cap and format repair, the tester returned structured `test_results` in every live run (E2E-07: 29; the Haiku drill: 11, then 7 after a loop-back), but no live run has yet looped back and then reached the project manager. Revisit with the next live five-role run; if the tester's JSON is still cut off at 4096, shorten its findings contract rather than raising the cap again.
- **The grant has two definitions that differ.** `.claude/agents/tester.md` grants `mcp__coursetools__test_runner` and no storage or retrieval, while `GRANT_MAP` gives the harness tester `read_entry`, `list_entries` and `retrieve`. These are different tool namespaces (coursetools for Claude Code subagents, storage and retrieval MCP for the harness), so both can hold, but nothing checks that they stay consistent. The narrative in `docs/routing-and-tool-grant-map.md` had drifted the same way (it still showed `write_entry` for planner, reviewer and tester); it was brought back in line on 2026-12-05 while writing this ADR. Revisit before the next change to any role's grant: one source should generate the others, or a policy test should compare them.
- **The review gate counts sections, not severity.** One high-severity rejected section passes the gate. The project manager and the human `ticket_update` checkpoint are the only stop after that. Revisit if a run reaches Done with a high-severity reviewer finding unresolved.
- **Role order is fixed by the `--path` argument.** `scripts/route_task_deterministic.py` (ADR-002) is not called by `eval/orchestrator.py`; the path is chosen by the operator. Revisit if a run is started with the wrong path, as E2E-02 was started with the wrong task.

## Evidence

- Grant map: `docs/routing-and-tool-grant-map.json`, `docs/routing-and-tool-grant-map.md`; `eval/orchestrator.py` (`GRANT_MAP`, `granted_tools`, `execute_tool` grant gate, `_ROLE_DESCRIPTIONS`).
- Agent definitions: `.claude/agents/planner.md`, `implementer.md`, `reviewer.md`, `tester.md`, `project-manager.md`, `orchestrator.md`.
- Gates and loop-back: `eval/orchestrator.py` (`review_gate`, `test_gate`, `REVIEW_ISSUE_LIMIT`, `MAX_GATE_FAILURES`, `NO_EVIDENCE`, format repair); `eval/test_loop_back.py`; `eval/run_controls.py` (`max_tokens_per_call = 4096`).
- Branching rules: `CLAUDE.md`, "Branching logic".
- Deterministic routing: `docs/adr/ADR-002-routing-deterministic-conversion.md`, `scripts/route_task_deterministic.py`.
- Over-broad grant cycle: `docs/calibration-log.md`, "2026-11-07: Over-broad tool grant (lab cycle)" (runs `RUN-20261107-054128`, `RUN-20261107-060001`; fix 034729f).
- Live runs: `docs/calibration-log.md`, "2026-12-05: Live end-to-end runs E2E-01 to E2E-05"; `.eval-artifacts/runs/capstone/E2E-01.json` to `E2E-05.json` and `.log`.
- Loop-back run: `.eval-artifacts/runs/capstone/E2E-06.json` and `E2E-06.log` (status `stopped`, 29 calls, 160,243 tokens, $0.694185).
- Open rule question: `docs/reflection-log.md`, entry 7.
