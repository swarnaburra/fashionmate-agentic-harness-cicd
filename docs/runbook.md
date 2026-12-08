# Operations Runbook: FashionMate Agentic Harness

Status: matches the repository as of 2026-12-05. Every command and number below comes from the file named next to it. Architecture and rationale are in `docs/architecture.md`.

## 1. Starting runs

### Without a key (no cost)

Build and enter the container, then run the suites and re-score committed evidence (`README.md`, "Basic path"):

```bash
docker build -t agentic_engineer_4 .
docker run -it --rm -v "${PWD}:/workspace" agentic_engineer_4
# inside the container
pytest eval/ -q
pytest eval/test_policy.py -q
python3 eval/run_holdout.py .eval-artifacts/runs/holdout-capstone --deterministic-only
```

Expected: all tests pass, and the holdout re-score prints `Deterministic checks: 86 / 98` (`README.md`, `docs/holdout-results.md`).

### One live end-to-end run (costs credit)

From PowerShell on the host (`README.md`, "Live runs"; `scripts/run-live.ps1`):

```powershell
.\scripts\run-live.ps1 -Out .eval-artifacts/runs/capstone/MY-RUN.json -MaxCostUsd 1.00 `
  -Path planner,implementer,reviewer,tester,project_manager `
  -Task "Ticket CSV-EXPORT-1: add an export tasks to CSV feature. ..."
```

- `-Out`, `-Task` and `-Path` are mandatory. `-Task` became mandatory after E2E-02 ran the harness default task (`docs/calibration-log.md`).
- The script's default cap is `1.00` (raised from `0.30` on 2026-12-06, which could not fit a five-role run: E2E-01 and E2E-04 were stopped by it). Pass `-MaxCostUsd` to set a different cap.
- Defaults: project `proj-csv`, approvals `interactive`, retrieval `real`, model `anthropic/claude-sonnet-4.6` at $3 / $15 per million tokens (`scripts/run-live.ps1`).
- The key is read at a hidden prompt and passed to the container by name (`-e OPENROUTER_API_KEY`), never on the command line or into a file.
- At each checkpoint the harness shows the previous role's handoff and summary and asks `Approve? [y/N]`, a role label (for example `engineering-lead`, never a personal name) and a note. Anything but `y` stops the run (`README.md`).

### Holdout set (costs about $2.70)

```powershell
.\scripts\run-holdout-live.ps1                   # all locked tasks, then scoring
.\scripts\run-holdout-live.ps1 -Only HO-07       # one task
```

Conditions (`scripts/run-holdout-live.ps1`, `eval/run_holdout_live.py`): project `glamup`, simulated retrieval, `HUMAN_APPROVAL_MODE=off` (recorded as `skipped`), per-task cap `$0.80` by default. Tasks that already have a transcript are skipped, so an interrupted run resumes without paying twice. Output: `.eval-artifacts/runs/holdout-capstone/` and `<dir>-report.json`. Never edit `docs/holdout-task-set.md`; it is locked.

### Launching a single role with its container permissions

```powershell
.\scripts\run-agent.ps1 <role> [command...]
```

Implementer and orchestrator get a read-write workspace and the memory volume; every other role gets a read-only workspace and no memory. An unknown role is refused with exit 1 (`scripts/run-agent.ps1`).

## 2. Monitoring

### During and after a run

| Watch | Where | Meaning |
|---|---|---|
| Exit code | console line "Exit code: ..." (`scripts/run-live.ps1`) | `0` completed; `3` stopped by a budget, a failed call, a failed gate or a human checkpoint (`eval/orchestrator.py`, `main`) |
| `status`, `stop_reason` | transcript JSON | `completed` or `stopped`, with the reason string |
| `escalated_to_human` | transcript JSON | true on any stopped run or a reviewer conflict |
| `human_approvals_skipped` | transcript JSON | true means no person approved anything in this run |
| `usage` | transcript JSON | tokens in/out, `model_calls`, `retries`, `estimated_cost_usd`, `human_wait_seconds` |
| `run_control_events` | transcript JSON | see table below |
| `events` of type `gate`, `human_approval`, `role_stopped` | transcript JSON | each gate result with `attempt` and `reason`; each checkpoint decision; a role cut off mid-way |
| Run audit log | transcript path with `.log` | one JSON line per store operation, including `authorization_denied` and `validation_rejected` |

`run_control_events` written by `eval/run_controls.py` and `eval/orchestrator.py`:

| Event | Written when |
|---|---|
| `budget_exceeded` | token, time or cost budget reached before the next call |
| `model_call_retry` | a transient error is retried (with `attempt`, `wait_seconds`) |
| `model_call_failed` | non-retryable error or retries exhausted |
| `loop_back` | a gate failed and work goes back to the implementer |
| `gate_halt` | a gate failed twice in a row, or gave no verdict |
| `format_repair` | a role's final JSON block was missing; one repair call made |
| `iteration_cap_hit` | a role used all `MAX_ROLE_ITERATIONS` |
| `human_wait` | a checkpoint was open; seconds excluded from the time budget |
| `run_stopped` | the run stopped; carries the reason |

### Persistent audit logs (git-ignored, `logs/`)

| File | Written by |
|---|---|
| `logs/storage-audit-log.jsonl` | storage MCP server |
| `logs/retrieval-audit-log.jsonl` | retrieval MCP server (`retrieval_served`, `classification_withheld`, `ceiling_capped`) |
| `logs/coursetools-audit-log.jsonl` | coursetools server, including `protected_path_denied` |
| `logs/human-approvals.jsonl` | `eval/human_approval.py`, `scripts/record_approval.py` |

Sources: `mcp-servers/storage/SCHEMA.md`, `mcp-servers/retrieval/SCHEMA.md`, `eval/red-team-results.md` (Prompt 4), `docs/audit-log-template.md` section 6.

### CI

The Audit Trail job always runs and posts `ci-audit-summary.md` as a PR comment; the full record is `ci-audit-trail-<sha>.json` in the `audit-trail` artifact, kept 90 days. It shows every gate result, per-check policy, integrity and deterministic results, `touches_policy`, and any authorization denials. A conditional gate that was skipped is recorded as `not_triggered`, not `success` (`docs/ci-step-design.md`, "Step: Audit trail").

## 3. Failure-mode playbook

| Symptom | Likely cause | What to do | Evidence / example run |
|---|---|---|---|
| `status: stopped`, `stop_reason` "cost budget reached" | Cap set below the measured cost of the path | Check `usage.estimated_cost_usd` per role. If the run was doing useful work, rerun with a cap from section 8. Do not raise the cap to rescue a run that was looping or over-reaching; read the transcript first. | E2E-01 ($0.3347 >= $0.30, also over-reach); E2E-04 ($0.3263 >= $0.30) (`docs/calibration-log.md`) |
| `stop_reason` "token budget reached" | Five-role run with loop-back exceeds `MAX_RUN_TOKENS` | Default is now 300,000. If a loop-back was cut off, decide whether a second implementer pass is worth the spend before raising it. | HO-05 and HO-07 run 1 at 150,000; HO-07 run 2 at 306,640 (`docs/holdout-results.md`) |
| `stop_reason` "time budget reached" | Agent time above 600 s | Human wait is already excluded. If the agents themselves took >600 s, raise `MAX_RUN_SECONDS` for that run and record why. | E2E-03 (1732.7 s, before the human-wait fix) |
| `loop_back` event, tester gate `passed: false` once | Tester found failing requirements | No action; the harness sends the report to the implementer and re-runs the tester. Watch the second gate result. | DRILL-haiku-5.5 (11 failing, then 7) (`docs/tool-evolution-drill.md`) |
| `gate_halt`, `stop_reason` "failed its gate 2 times in a row" | Same phase failed twice | Run is escalated. Read both gate reasons and the implementer's revision. Decide: fix the task or plan, change the model, or close as Needs Work. Do not rerun unchanged. | DRILL-haiku-5.5; HO-05 run 2 (reviewer failed twice) |
| `gate_halt` with reason starting "no verdict", or `format_repair` event | Role's final JSON block missing or cut off | If repair succeeded, no action. If the halt happened, the tester output is the problem, not the implementation. If it recurs at 4096 tokens, shorten the tester's findings contract rather than raising the cap (ADR-008). | E2E-06 (both tester replies cut off at 2048) |
| `authorization_denied` in the run `.log` or a server audit log | A role called a tool or wrote an entry type it is not granted | The call was refused before it ran. Read the role's output to see why it tried. If the grant is genuinely needed, follow the policy change process (PR with justification, `docs/governance-policy.md`). Never widen a grant to rescue one run. | Pre-fix over-reach in E2E-01; denials since then are test-only (`eval/test_entry_type_scope.py`, ADR-007) |
| `validation_rejected` in the audit log | Write failed schema or classification rules (for example `confidential` content) | The write was refused and the agent got an error it can correct. Check whether the content really is confidential; if so it must not be stored. | HO-05 run 1: implementer write with `confidential` refused (`.eval-artifacts/runs/holdout-capstone/HO-05.log`); E2E-01 write missing required fields |
| `stop_reason` "human checkpoint plan_approval ... rejected" | Approver rejected the plan | Intended behavior. Correct the task or path and start a new run with a new `-Out`. | E2E-02 (wrong task) |
| Run fails before any model call: "OPENROUTER_API_KEY is not set" | No key in the environment | Rerun the script and enter the key at the hidden prompt. Nothing was spent. | Pre-flight in `run_orchestrator`; test `test_live_run_without_a_key_fails_before_any_model_call` |
| `model_call_failed` with HTTP 401 or 402, `stop_reason` "... not retryable" | Bad or revoked key (401) or no credit (402) | Not retried by design. Fix the key (section 7) or add credit, then rerun. | `.eval-artifacts/runs/capstone/E2E-01-attempt1-401.json` (planner, HTTP 401) |
| `model_call_failed` "retries exhausted" | Provider errors (429, 5xx, timeouts) persisted through 3 retries | Wait and rerun. If repeated, check provider status before spending more. | Retry policy in `eval/run_controls.py` |
| CI: Policy Test Suite, Governed File Check, Evaluation Harness (deterministic) or Pipeline Integrity Check fails | A governed change broke a policy check, a test, or weakened `ci.yml` | Open the job's JSON report artifact and the audit summary per-check line. Fix the change; do not add `continue-on-error` (integrity check `gates_not_soft` will fail). | PR #8: `continue-on-error` on policy-gate failed `gates_not_soft` and blocked merge (`docs/ci-step-design.md`) |
| CI: Advisory Code Review green but summary says "no review performed (reason)"; `review_performed: false` in `review-audit.json` | Missing `ADVISORY_REVIEW_API_KEY`, or the model call failed (for example HTTP 402) | Advisory never blocks merge. Fix the key or credit if a review is wanted, then re-run the job. | PR #18 HTTP 402 case (`docs/calibration-log.md`, 2026-12-03) |
| Reviewer gate passes but tester fails many requirements | Review gate counts sections, not severity | Treat the tester result as authoritative. At `ticket_update`, read the reviewer findings yourself. | DRILL-haiku-5.5 (reviewer 1 rejected, tester 11 failing) |

## 4. Escalation rules

Hand the run to a human when any of these hold. Each already sets `escalated_to_human: true` in the transcript (`eval/orchestrator.py`):

- any `status: stopped` run (budget, failed call, gate halt, rejected checkpoint);
- two reviewers disagree on the same section;
- a gate gives no verdict.

Also escalate, by policy (`docs/governance-policy.md`, orchestrator autonomy):

- before any `delete_entry`;
- before rebuild-and-deploy;
- when a run would be reported as passing on deterministic checks alone without the rubric having run.

Who (role labels, as used in the logs and policy):

| Situation | Role |
|---|---|
| Plan and ticket checkpoint decisions; triage of stopped runs | `engineering-lead` (the approver label used in every live run, `docs/calibration-log.md`) |
| Policy drift, grant changes, allow-list changes | policy owner (`docs/governance-policy.md`, "Policy maintenance") |
| Drift or incident in a deployed environment | on-call engineer, plus the policy owner (`docs/governance-policy.md`, "Escalation in production") |

## 5. Deterministic fallback rule

**Rule.** When a step has a written, tested deterministic implementation, the deterministic result is authoritative, and an agent's output for that step is never used in its place. When an agentic step fails or is in doubt, fall back to the deterministic tool for any part of it that has one, and to a human for the rest. Never fall back from a deterministic step to an agent.

| Step | Deterministic tool | Status | Fallback behavior |
|---|---|---|---|
| Citation list | `scripts/assemble_citations.py` (ADR-003) | in the harness | Always used; overwrites the model's list. To re-derive citations for any transcript: `python scripts/assemble_citations.py --input <transcript.json> --output <citations.json>` |
| Handoff validation | `scripts/validate_handoff_deterministic.py` against `schemas/handoff.json` (ADR-001) | script, not called by the harness | If a handoff looks malformed, validate it with this script; a rejection means the handoff does not go forward. Checks required-field presence only. |
| Routing changed files to a role | `scripts/route_task_deterministic.py` (ADR-002, Proposed) | script, not called by the harness | Use it to decide which role owns a set of changed files instead of asking an agent. Known gap: every `.md` path, including agent prompts, routes to `project-manager`; route prompt files to a human reviewer instead. |
| Ticket status | `decide_ticket_update(summary)` in `scripts/ticket_status.py` (ADR-004, Proposed) | **not written** | Until it exists, the fallback is the human at `ticket_update`. Apply the ADR-004 table by hand: any failing test or escalated run is never `Done`; a missing ticket id or aggregate-only test result means no update and an open question. |
| Gates, loop-back, halt, budgets, grants | `eval/orchestrator.py`, `eval/run_controls.py` | in the harness | Already deterministic; never overridden by an agent's claim of success. |

## 6. Rollback procedure

**Code, prompt, policy or allow-list change that misbehaves.**

1. Identify the commit from the PR or the CI audit trail (`ci-audit-trail-<sha>.json` names the SHA).
2. On a new branch, `git revert <sha>`. Revert the whole focused commit, so a grant, its allow-list, the policy entry and the policy test move together; a partial revert fails `eval/test_policy.py` (ADR-009, "Costs").
3. Open a PR. CI re-runs the Policy Test Suite, Governed File Check, Evaluation Harness and Pipeline Integrity Check on the revert. Merge only when the required checks are green.
4. If the change was a model or budget setting rather than code, revert the setting and rerun the reference task live (section 9).

ADR-004's rollback note gives the worked example: one focused commit, so `git revert` restores the agent definition, prompt, map row, policy entry, policy test and CI line together (`docs/step-classification.md`).

**Allow-list or policy rollback.** Same procedure. These paths set `touches-policy=true` in CI (`.github/workflows/ci.yml`), so the audit trail records that the revert touched policy.

**Restoring a decision entry.** In live harness runs there is nothing to restore: the store is in memory and is discarded at the end of the run (ADR-006). On the storage MCP server, deletes are soft and the row is kept (`mcp-servers/storage/SCHEMA.md`), but there is no undelete operation; restore by having the implementer or orchestrator write a new `decision` entry with the corrected content, or revise with `update_entry` (classification is kept).

**Restoring a checkpoint decision.** The approval log is append-only and the latest decision for a run wins. Record a new decision; do not edit `logs/` (agents cannot, it is a protected path):

```bash
python scripts/record_approval.py record --checkpoint <plan_approval|ticket_update> \
  --run-id <run> --decision <approved|rejected|changed> --approver <role-label> --note "<why>"
python scripts/record_approval.py check --checkpoint <...> --run-id <run>
```

**Rollbacks are not logged automatically.** No script or CI step writes a rollback event. Until one exists, record each rollback by hand: add a dated entry to `docs/calibration-log.md` with the reverted SHA, the revert PR, the symptom, the layer, and the run or CI evidence, in the same format as the existing entries.

## 7. Key and secret rotation

OpenRouter keys are the only secrets. There are two in CI, each scoped to one step (`docs/ci-step-design.md`, "Repository secrets"):

| Secret | Used by |
|---|---|
| `OPENROUTER_API_KEY` | `eval-gate`, step "Run rubric harness (advisory)"; also local live runs |
| `ADVISORY_REVIEW_API_KEY` | `advisory-review`, step "Run advisory agentic review" |

To rotate (or on any suspected leak):

1. Create a new key on openrouter.ai, then revoke the old one there.
2. Update the GitHub repository secret with the same name (`OPENROUTER_API_KEY` or `ADVISORY_REVIEW_API_KEY`). Do not move it to job-level or workflow-level `env`; `secrets_step_scoped` will fail.
3. For local live runs, close the PowerShell window that held the old key; the scripts read the key again at a hidden prompt.
4. Confirm: rerun the CI job and check `review-audit.json` shows `advisory_review_key_present: true`; for live runs, a short run that reaches the first model call.

Never paste a key into chat, a file, a transcript, a commit or a command line. The audit trail redacts token-shaped values (`sk-or-`, `sk-ant-`, GitHub tokens, Bearer values), but that is a safety net, not permission (`docs/ci-step-design.md`).

## 8. Budget tuning

Measured costs at Sonnet 4.6 prices ($3 / $15 per million tokens), from the transcripts' per-role `usage`:

| Measure | Value | Source |
|---|---|---|
| Per role, planner to tester | $0.09 to $0.17 (implementer highest) | E2E-05 and E2E-07 per-role usage |
| Per role, project manager | $0.04 to $0.05 | same |
| Per role, early measurement | $0.10 to $0.11 | E2E-04 (`docs/calibration-log.md`) |
| Five-role run, no loop-back | $0.5394 (E2E-05), $0.5936 (E2E-07) | `docs/calibration-log.md` |
| Five-role run with one loop-back (halted) | $0.6942 (E2E-06) | same |
| Tokens, five-role runs | 143k to 162k before finishing or stopping | `docs/holdout-results.md` |
| Holdout run 1, 7 tasks | $2.68 plus $0.17 judge | `docs/holdout-results.md` |
| Haiku 5.5, five-role | $0.0209 (did not complete) | `docs/tool-evolution-drill.md` |

Guidance:

- Set the cap from measurement plus headroom, never before a measured run. $0.30 was guessed and stopped E2E-01 and E2E-04 (ADR-009).
- Five-role path: `-MaxCostUsd 1.00` covers one loop-back. `0.60` covers a run without loop-back only.
- Budgets are checked before each call, so a run can overshoot by one call (up to `MAX_TOKENS_PER_CALL` output plus that call's input). Leave at least one call's cost of headroom below what you are willing to spend.
- Changing the model: set `PRICE_INPUT_PER_MTOK` and `PRICE_OUTPUT_PER_MTOK` (`-PriceInPerMTok`, `-PriceOutPerMTok`) to the model's real prices, or the cost estimate and cap are wrong.
- Do not change the holdout `cost` check threshold (40,000 tokens) after seeing results; set it from runs that are not the ones being scored (ADR-005).

## 9. Model change procedure

From `docs/tool-evolution-drill.md`, "Fix and result": **a model change is a governed change.**

1. Change one variable: the model, with its prices (`scripts/run-live.ps1 -Model ... -PriceInPerMTok ... -PriceOutPerMTok ...`). Keep task, path, project, retrieval backend, prompts, grants, gates and cap fixed.
2. Run the reference task (CSV-EXPORT-1, five-role path) live through both human checkpoints.
3. Adopt only if the run completes with all tester results passing and the reviewer gate passing, at or below the current cost per accepted run.
4. Then run the holdout set (`scripts/run-holdout-live.ps1`) as the second check before adoption.
5. Record the result in `docs/calibration-log.md` and change the default (`ORCHESTRATOR_MODEL` in `eval/orchestrator.py`, `-Model` in `scripts/run-live.ps1`) through a PR, so CI runs the governed checks.

Precedent: Haiku 5.5 was 28x cheaper but halted after the tester gate failed twice (11, then 7 failing requirements), so Sonnet 4.6 stays the default. A mixed configuration (cheaper planner and project manager) is the next experiment, through the same steps (`docs/tool-evolution-drill.md`).

## Recovering from "Docker Desktop cannot continue because the disk is full" (Windows)

Seen on 2026-12-06 during the fresh-clone test (`docs/calibration-log.md`). Deleting images frees space inside Docker's WSL disk file but does not shrink the file on Windows, so the last step is required.

1. Free a little room so Docker can start: empty the Recycle Bin and `%TEMP%`.
2. Start Docker Desktop, then remove what is not needed: `docker container prune -f`; `docker image rm <old images>` (never the image you run); `docker builder prune -a -f`; check with `docker system df`.
3. Quit Docker Desktop, then `wsl --shutdown`.
4. Find the disk file: `Get-ChildItem "$env:LOCALAPPDATA\Docker\wsl" -Recurse -Filter *.vhdx`.
5. In an administrator PowerShell, compact it with `diskpart` using a script file containing: `select vdisk file="<path to docker_data.vhdx>"`, `attach vdisk readonly`, `compact vdisk`, `detach vdisk`, `exit`; run `diskpart /s <script>`.
6. Check free space: `Get-PSDrive C`. On the author's laptop this took free space from 1.2 GB to 39.2 GB.
