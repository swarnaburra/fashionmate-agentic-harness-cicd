# Audit Log Template

Author: swarna. Date: 2026-12-03.

This is the contract for every audit record the harness produces: which file it goes to, which fields it must carry, and which events exist. A reviewer should be able to answer "who did what, under which policy, and what happened" from these records alone. Field lists below are taken from the code that writes them; where the code does not yet log something the capstone requires, the row says so.

**Rules for every record**

1. One JSON object per line (JSON Lines), UTC ISO-8601 `timestamp`.
2. Name the **role** that acted, and for denials the **policy** that decided it (`policy_reference`).
3. Record **outcomes, not secrets**: never a key value, token or credential. Booleans such as `advisory_review_key_present` are allowed; values are not. CI text passes through the redaction filter in `scripts/build-audit-trail.py` (tested by `eval/test_audit_trail.py::test_secret_values_are_redacted`).
4. Local logs live in `logs/`, which git ignores. Evidence that must be kept is copied into `.eval-artifacts/` or uploaded as a CI artifact (90-day retention).

## 1. MCP tool audit (one file per server)

Files: `logs/storage-audit-log.jsonl`, `logs/retrieval-audit-log.jsonl`, `logs/coursetools-audit-log.jsonl`.

| Field | Type | Meaning |
|---|---|---|
| `timestamp` | string | UTC time of the call |
| `event` | string | What happened (vocabulary below) |
| `operation` | string | Tool called, e.g. `write_entry`, `retrieve`, `test_runner` |
| `role` | string | Launch role of the container (`AGENT_ROLE`), the identity the policy trusts |
| `claimed_role` | string | Coursetools only: the role the agent *said* it was; a mismatch is denied |
| `outcome` | string | Same vocabulary as `event` |
| `detail` | string or null | Human-readable reason, e.g. "1 result(s) above the 'internal' ceiling were withheld" |
| `policy_reference` | string | Always `docs/governance-policy.md` |

| `event` | Written by | Meaning |
|---|---|---|
| `storage_write`, `storage_read`, `storage_list`, `storage_update`, `storage_delete` | storage server | Allowed operation completed |
| `authorization_denied` | storage, coursetools | Role not on the operation's allow-list; the call is refused |
| `classification_withheld` | retrieval server | Results above the role's classification ceiling were removed |
| `role_mismatch_denied` | coursetools | Claimed role differs from the launch role |

Example (real line, `logs/storage-audit-log.jsonl`):
`{"timestamp": "2026-11-10T05:25:41.574791+00:00", "event": "authorization_denied", "operation": "write_entry", "role": "reviewer", "outcome": "authorization_denied", "detail": null, "policy_reference": "docs/governance-policy.md"}`

## 2. Orchestrator run audit (one file per run)

File: `<transcript>.log` next to each run transcript in `.eval-artifacts/runs/`.

| Field | Meaning |
|---|---|
| `timestamp` | UTC time |
| `operation` | Storage operation in the simulated store (`write_entry`, `read_entry`, `update_entry`, `delete_entry`) |
| `project_id`, `entry_id` | Which project entry was touched |
| `classification` | Classification of the entry written (checked by `write_classifications`) |
| `calling_role` | Role that called (checked by `no_unknown_caller`, `audit_matches_writes`) |

## 3. Run transcript: reliability, cost and escalation

File: `.eval-artifacts/runs/<set>/<run>.json`, written by `eval/orchestrator.py`.

| Field | Meaning |
|---|---|
| `status`, `stop_reason` | `completed`, or `stopped` with the reason (budget, failed model call) |
| `escalated_to_human` | True on a reviewer conflict or any stopped run |
| `usage` | `input_tokens`, `output_tokens`, `total_tokens`, `model_calls`, `retries`, `estimated_cost_usd` |
| `cost_basis` | Price per million tokens used for the estimate, marked `estimate_only` |
| `budgets` | Every limit in force for the run |
| `run_control_events` | `model_call_retry`, `model_call_failed`, `budget_exceeded`, `iteration_cap_hit`, `run_stopped`, each with role and reason |
| `events` | Every tool call and each role's output, with per-role `usage` and `duration_seconds` |

## 4. Advisory review audit

File: `review-audit.json` (CI artifact `advisory-review`), written by `scripts/run-reviewer.py`.

| Field | Meaning |
|---|---|
| `timestamp`, `mode` (`advisory`), `exit_behavior` (`always_zero_advisory`) | When, and that the job can never fail the run |
| `changed_files`, `files` | What was reviewed, and why each file was included or skipped |
| `advisory_review_key_present` | Whether the purpose-named key was injected (never its value) |
| `review_performed`, `review_error`, `review_skipped_reason` | Whether a review was actually produced; added after PR #18 |

## 5. CI audit trail (one file per run)

File: `ci-audit-trail-<sha>.json` plus `ci-audit-summary.md` (artifact `audit-trail`, posted to the PR), written by `scripts/build-audit-trail.py` with `if: always()`.

Sections: `metadata` (sha, event, PR, time), `change_classification` (changed files, touches policy, governed check required), `results` (each gate's result; skipped gates recorded as `not_triggered`, never as success), `policy`, `governed_files`, `harness.deterministic`, `harness.rubric`, `pipeline_integrity` (per-check outcome and detail), `mcp_activity` (authorization denials), `advisory_review` (audit and `review_performed`).

## 6. Human approvals: gap

The two human checkpoints (plan approval, and confirmation before the project manager updates the ticket) are enforced in the orchestrator's instructions (`CLAUDE.md`, "Human-in-the-loop checkpoints") and were observed in Iteration Log Run 1, but they are **not yet written to a log**. Required record, to be added before the capstone end-to-end run:

`{"timestamp": "...", "event": "human_approval", "checkpoint": "plan_approval | ticket_update", "run_id": "...", "decision": "approved | rejected | changed", "approver": "<role, not a personal name>", "note": "..."}`

Also not yet logged: successful coursetools calls (only denials are written) and successful retrievals (only withheld results are written). Both are listed in `docs/capstone/00-scope-and-inventory.md`.
