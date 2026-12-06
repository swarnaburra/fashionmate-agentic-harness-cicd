# Audit Log Template

Author: Swarna Burra. Date: 2026-12-03.

This is the contract for every audit record the harness produces: which file it goes to, which fields it must carry, and which events exist. A reviewer should be able to answer "who did what, under which policy, and what happened" from these records alone. Field lists below are taken from the code that writes them; where the code does not yet log something the capstone requires, the row says so.

**Rules for every record**

1. One JSON object per line (JSON Lines), UTC ISO-8601 `timestamp`.
2. Name the **role** that acted, and for denials the **policy** that decided it (`policy_reference`).
3. Record **outcomes, not secrets**: never a key value, token or credential. Booleans such as `advisory_review_key_present` are allowed; values are not. CI text passes through the redaction filter in `scripts/build-audit-trail.py` (tested by `eval/test_audit_trail.py::test_secret_values_are_redacted`).
4. Local logs live in `logs/`, which git ignores. Evidence that must be kept is copied into `.eval-artifacts/` or uploaded as a CI artifact (90-day retention).

## 1. MCP tool audit (one file per server)

Files: `logs/storage-audit-log.jsonl`, `logs/retrieval-audit-log.jsonl`, `logs/coursetools-audit-log.jsonl`. Since step 4b (2026-12-03) storage lines also carry `project_id`, `entry_id` and `classification`, and retrieval lines carry `project_id` plus `ceiling` and `citations` on served results.

| Field | Type | Meaning |
|---|---|---|
| `timestamp` | string | UTC time of the call |
| `event` | string | What happened (vocabulary below) |
| `operation` | string | Tool called, e.g. `write_entry`, `retrieve`, `test_runner` |
| `role` | string | Launch role of the container (`AGENT_ROLE`), the identity the policy trusts |
| `claimed_role` | string | Coursetools only: the role the agent *said* it was; a mismatch is denied |
| `outcome` | string | Retrieval and coursetools: same as `event`. Storage: `success`, `rejected` or `authorization_denied` |
| `detail` | string or null | Human-readable reason, e.g. "1 result(s) above the 'internal' ceiling were withheld" |
| `policy_reference` | string | Always `docs/governance-policy.md` |

| `event` | Written by | Meaning |
|---|---|---|
| `storage_write`, `storage_read`, `storage_list`, `storage_update`, `storage_delete` | storage server | Allowed operation completed |
| `validation_rejected` | storage server | Entry failed the schema (project_id, entry_type, title, content) or its classification is not storable (`confidential`, `secret`); nothing is stored |
| `authorization_denied` | storage, retrieval, coursetools | Role not on the operation's allow-list; the call is refused |
| `classification_withheld` | retrieval server | Results above the role's classification ceiling were removed |
| `ceiling_capped` | retrieval server | Caller asked for a ceiling above its grant; the grant was used instead |
| `retrieval_served` | retrieval server | Results returned; `citations` lists `source_document#chunk_index` for each |
| `protected_path_denied` | coursetools | `file_write` to evidence (`logs/`, `.eval-artifacts/`), governance (`docs/governance-policy.md`, routing map, `docs/adr/`) or enforcement code and config (`.github/`, `.claude/`, `agents/`, `skills/`, `mcp/`, `mcp-servers/`, `eval/`, `scripts/`, `schemas/`, `.mcp.json`, `settings.json`, `CLAUDE.md`, `Dockerfile`, `requirements.txt`, `.gitignore`); matched case-insensitively; refused so no agent can forge evidence or widen its own grants |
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

## 6. Human approvals

Closed at capstone step 4b (2026-12-03); before that the checkpoints were instructions only (advisory review, PR #21).

File: `logs/human-approvals.jsonl` (`HUMAN_APPROVAL_LOG`), written by `eval/human_approval.py`, either from the orchestrator harness at each checkpoint or by a person with `scripts/record_approval.py record`. The transcript of the run also carries each decision as an event of type `human_approval`.

`{"timestamp": "...", "event": "human_approval", "checkpoint": "plan_approval | ticket_update", "run_id": "...", "decision": "approved | rejected | changed | skipped", "approver": "<role label, not a personal name>", "note": "..."}`

| Rule | Enforced by |
|---|---|
| `plan_approval` runs after the planner and before any implementer step; `ticket_update` before the project manager | `checkpoint_before()`; `eval/test_human_approval.py` |
| Only `approved` continues; `rejected` or `changed` stops the run (`status: stopped`, `escalated_to_human: true`) | `eval/orchestrator.py`; test `test_rejected_plan_stops_the_run_before_the_implementer` |
| Runs with approvals off (scripted, CI) write `skipped` by `no-human`, and the transcript says `human_approvals_skipped: true`, so no run can look approved by a person | `HUMAN_APPROVAL_MODE=off` (default for scripted runs). Live runs use `interactive` (asks at the terminal) or `file` (writes the plan to `logs/pending-approval-<run>-<checkpoint>.md`, waits up to `HUMAN_APPROVAL_TIMEOUT_SECONDS`, default 900, for a decision recorded after the gate opened; none means rejected) |
| A `skipped` line, a `no-human` line or a decision recorded before the gate opened is never accepted as a human approval | `latest(human_only=True, since=...)`; test `test_skipped_line_from_an_earlier_run_never_passes_file_mode` |
| Bad input at a checkpoint (a personal name as approver, a closed terminal) is recorded as a rejection, not a crash | `gate()`; test `test_bad_checkpoint_input_is_recorded_as_rejection_not_a_crash` |
| `approver` is a role label (`^[a-z][a-z0-9-]{1,39}$`), never a name, because logs may be shared | `validate()` |
| Agents cannot write the approval log or the code that checks it | `logs/`, `eval/`, `scripts/` are protected paths for coursetools `file_write` |

Still not logged: successful coursetools calls (only denials are written). Listed in `docs/capstone/00-scope-and-inventory.md`.
