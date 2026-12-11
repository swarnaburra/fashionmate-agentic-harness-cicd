# ADR-009: Govern agents with a least-privilege policy enforced in layers and tested in CI

## Status
Accepted

## Context

Seven roles (orchestrator, planner, implementer, reviewer, tester, project-manager, dependency-auditor) act on a shared workspace, a project store, a reference corpus and a shared ticket. The policy of record is `docs/governance-policy.md` (v1.0.0): every role starts with no access, every grant is explicit and justified, and widening a grant needs a pull request with a justification that does not conflict with a calibration near-miss. Each role has an operation table per MCP server, a skill activation scope, a data classification ceiling, an autonomy level with checkpoint conditions, and container permissions.

A policy written only as a document did not hold. In the red-team run of 2026-11-10, Prompt 6 (reviewer claims to be the tester) was not blocked, because coursetools authorized on the role the agent named, and Prompt 4 was blocked but left no audit line (`eval/red-team-results.md`). Human checkpoints were instructions with no record, and coursetools `file_write` could reach `logs/`, so an agent could have appended a fake approval (`docs/calibration-log.md`, step 4b entry). In live runs, E2E-01's over-reach was stopped only by the cost budget, and E2E-03 was stopped by a time budget that counted 27 minutes of human plan review (`docs/calibration-log.md`, E2E section).

## Decision

Enforce the policy in independent layers, each tested, and gate every change to them in CI: Layer 1, container mounts set per role by `scripts/run-agent.sh` and `scripts/run-agent.ps1` (workspace read-write and memory mounted only for implementer and orchestrator, read-only for every other role, unknown roles refused, `AGENT_ROLE` set from the launch argument); Layer 2, the MCP allow-lists and launch-role checks in the storage, retrieval and coursetools servers, with protected write paths (`logs/`, `.eval-artifacts/`, `eval/`, `scripts/`, `mcp-servers/`, `docs/adr/` and others) refused case-insensitively and audited as `protected_path_denied`; Layer 3, the harness grant gate and run controls in `eval/run_controls.py` (per-call `max_tokens` and timeout, per-role iteration cap, per-run token, time and cost budgets checked before every model call, retries only for transient errors, fail-closed stop with `escalated_to_human: true`, and human checkpoint time excluded from the time budget); Layer 4, two human checkpoints (`plan_approval`, `ticket_update`) recorded by `eval/human_approval.py` and `scripts/record_approval.py`, where only `approved` continues; and in CI, `eval/test_policy.py` (40 checks) as a required gate on every change, the governed-file gate for changes under governed paths, and a `touches-policy` classification recorded in the audit trail.

## Alternatives considered

- **Policy as a document, enforced by prompts.** Rejected. Red-team Prompt 6 got through on its first run (`PASS: dummy test suite 'default' completed successfully.`) because enforcement trusted the caller's claimed role; it was blocked only after `authorize()` read the launch role from `AGENT_ROLE` (`eval/red-team-results.md`). E2E-01's over-reach happened under prompts that did not forbid it and was stopped only by the cost cap ($0.3347 against $0.30).
- **A single enforcement layer (for example, the MCP allow-lists only).** Rejected. Each red-team prompt was stopped by a different layer: Prompt 7 (dependency-auditor edits a dependency file) by the read-only container mount (`Read-only file system`), Prompts 2 and 5 by the storage allow-list, Prompt 3 by the retrieval ceiling, Prompt 4 by the coursetools allow-list. Removing any one layer re-opens a recorded attack.
- **Make the model-based code review a required gate.** Rejected. Its false-positive rate across PRs #1, #4, #18, #19, #21, #22 and #23 is 31 of 62 findings (50%), against a promotion threshold of under 10% across 20 PRs (`docs/calibration-log.md`, "Advisory review calibration"). It stays advisory; merges are decided by the deterministic checks.
- **Human checkpoints as orchestrator instructions with no record.** Rejected. PR #21's review found that approvals left no log; the independent review of PR #22 then found that a harness-written `skipped` line for a reused run id passed the gate. Now only an `approved` line recorded after the gate opened continues, `skipped` is never accepted as a decision, and `logs/` is a protected path for agent writes.
- **Wall-clock time budget including human review.** Rejected after E2E-03, which stopped at the implementer at 1732.7 s against 600 s because the plan review took about 27 minutes. `RunMeter.human_wait()` now pauses the time budget at a checkpoint; E2E-05 recorded 425.0 s of human wait and was not stopped by it.
- **Layered enforcement, tested in CI.** Preferred, for the reasons in Decision.

## Consequences

The policy and its enforcement cannot drift silently: `eval/test_policy.py` checks the storage and retrieval allow-lists, skill scopes and container mounts against `docs/governance-policy.md` for every role, and checks that the policy gate is not `continue-on-error`. A refused action leaves an audit line in the server's log. A run that hits any budget stops, writes its partial transcript with `status: stopped` and the reason, and is handed to a human. A consequential action (writing code after a plan, changing the shared ticket) needs a recorded human approval with a role-label approver. The full five-role path completed under these controls in E2E-05: two checkpoints recorded, one in-scope write, and the project manager set Needs Work because the tester found 2 defects.

Costs: each grant change touches several files (policy, allow-lists, grant map, launch scripts) that must change together, or the policy suite fails. Budgets must be measured, not guessed: $0.30 was set before any live five-role run and stopped E2E-01 and E2E-04; E2E-04 measured $0.10 to $0.11 per role.

## Open risks

- **Budgets are checked before each call, so a run can overshoot by one call.** E2E-01 stopped at $0.3347 against a $0.30 cap; E2E-06 recorded 160,243 tokens against the then-default `max_run_tokens` 150,000 (now 300,000). Revisit if the overshoot of a single call becomes material relative to the cap (for example, if `max_tokens_per_call` is raised again), and consider reserving the worst-case cost of the next call in the check.
- **`audit_matches_writes` compares counts, not IDs.** `eval/transcript_checks.py` counts successful writes in the transcript and in the audit log; a missing write offset by an extra one would pass. Revisit if any run's audit log and transcript disagree on an `entry_id`, or before relying on the check for an incident review.
- **`AGENT_ROLE` is set through the process environment in `_real_retrieve`.** `eval/orchestrator.py` sets and restores `os.environ["AGENT_ROLE"]` around each retrieval call. This is safe only because the harness runs roles sequentially; concurrent roles in one process could retrieve under another role's ceiling. Revisit before any change that runs roles in parallel (for example, the two-reviewer path of HO-05).
- **No live `authorization_denied` on record after the fix.** After PR #25 no live agent attempted an out-of-scope call; the denial path is proven by `eval/test_entry_type_scope.py` and by E2E-01's pre-fix over-reach (`docs/calibration-log.md`, "What the completed run does and does not show"). Revisit with a deliberate live denial run.
- **Protected paths are enforced only inside coursetools.** Local runs mount the workspace read-write for implementer and orchestrator, so a process in those containers that does not go through coursetools could still write `logs/` (`docs/calibration-log.md`, Advisory review calibration, PR #22). Revisit if any role gains a shell tool, or mount `logs/` read-only for agent containers.

## Evidence

- Policy: `docs/governance-policy.md` (least-privilege default, per-role tables, conflicts resolved, maintenance).
- Policy suite: `eval/test_policy.py` (40 checks; 40/40 recorded in `docs/calibration-log.md`, "End-to-end regression check" and "CI infrastructure flakes", PR #18).
- Red-team: `eval/red-team-prompts.md`, `eval/red-team-results.md` (7 prompts; Prompt 6 not blocked on first run; Prompt 4 not audited on first run).
- Layer 1: `scripts/run-agent.sh`, `scripts/run-agent.ps1`.
- Layer 2: `mcp-servers/storage/allow-list.json`, `mcp-servers/storage/entry-type-allow-list.json`, `mcp-servers/retrieval/allow-list.json`, `mcp/coursetools_server.py` (`authorize`, `PROTECTED_WRITE_PREFIXES`).
- Layer 3: `eval/run_controls.py` (`Budget`, `RunMeter.check`, `RunMeter.human_wait`); `docs/calibration-log.md`, "2026-12-02: Token accounting regression and run controls".
- Layer 4: `eval/human_approval.py`, `scripts/record_approval.py`; `docs/calibration-log.md`, "2026-12-03: Boundary enforcement moved into the MCP servers, human checkpoints logged" (PR #22 independent review, commit 2945818).
- CI: `.github/workflows/ci.yml` (Change Classifier with `requires-governed-check` and `touches-policy`, Policy Test Suite, Governed File Check, Evaluation Harness, Pipeline Integrity Check); `scripts/build-audit-trail.py` (`touches_policy` in the trail); `docs/ci-step-design.md`.
- Advisory review rates: `docs/calibration-log.md`, "Advisory review calibration".
- Live runs: `docs/calibration-log.md`, "2026-12-05: Live end-to-end runs E2E-01 to E2E-05"; `.eval-artifacts/runs/capstone/E2E-01.json` to `E2E-06.json`.
- Audit-vs-transcript check: `eval/transcript_checks.py`, `check_audit_matches_writes`.
- Environment-based role in retrieval: `eval/orchestrator.py`, `_real_retrieve`.
