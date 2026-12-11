# Architecture Write-up: FashionMate Agentic Harness

Status: describes the repository as of 2026-12-05. Every claim below names the file it comes from. Where the code and a document disagree, the code is cited.

## 1. Workflow

**Trigger.** An operator starts one run for one ticket. Live runs go through `scripts/run-live.ps1`, which makes `-Task`, `-Path` and `-Out` mandatory and runs `eval/orchestrator.py` inside the course container (`scripts/run-live.ps1`). `-Task` became mandatory after E2E-02 was started without `--task` and ran the harness default task (`docs/calibration-log.md`, "2026-12-05: Live end-to-end runs E2E-01 to E2E-05").

**Inputs.** The task text (reference ticket `CSV-EXPORT-1`, "export tasks to CSV", specified in `docs/prd.md`), an ordered role path, a project id (default `proj-csv`), a retrieval backend (`real` or `sim`), a human approval mode, and run budgets from environment variables (`scripts/run-live.ps1`, `eval/run_controls.py`, `README.md`).

**Outputs.** A transcript JSON at the `--out` path and an audit log at the same path with a `.log` extension (`eval/orchestrator.py`, `run_orchestrator`). The transcript carries `status`, `stop_reason`, `model`, `usage`, `budgets`, `run_control_events`, `events`, `escalated_to_human`, `human_approval_mode`, `retrieval_backend` and `human_approvals_skipped`. The process exits `0` when the run completed and `3` when it was stopped (`eval/orchestrator.py`, `main`). Human decisions are also written to `logs/human-approvals.jsonl` (`eval/human_approval.py`).

**Acceptance criteria** (`CLAUDE.md`, "Workflow goal and acceptance criteria"). A run is accepted only when:

- the feature behaves as the PRD describes,
- the Reviewer reports no unresolved high-severity issues, and
- the Tester reports all tests passing.

The first run where all of these held, with a human-approved plan and a human-approved ticket update, is E2E-07: reviewer gate passed with 0 rejected sections, 29 tester results all `pass`, ticket set to Done (`docs/calibration-log.md`, "2026-12-05: Loop-back enforced, E2E-06 and E2E-07"; `.eval-artifacts/runs/capstone/E2E-07.json`).

## 2. Roles and what each may do

The harness grant is `GRANT_MAP` in `eval/orchestrator.py`; the harness itself acts as `orchestrator` with `ORCHESTRATOR_TOOLS`. Entry types come from `mcp-servers/storage/entry-type-allow-list.json`; retrieval ceilings from `mcp-servers/retrieval/allow-list.json`.

| Role | Harness tools (`GRANT_MAP`) | Entry types it may write | Retrieval ceiling | Autonomy (`docs/governance-policy.md`) |
|---|---|---|---|---|
| planner | `read_entry`, `list_entries`, `retrieve` | none | `internal` | low |
| implementer | `write_entry`, `read_entry`, `list_entries`, `update_entry`, `retrieve` | `decision` only | `internal` | medium |
| reviewer | `read_entry`, `list_entries`, `retrieve` | none | `internal` | low |
| tester | `read_entry`, `list_entries`, `retrieve` | none | `internal` | medium |
| project_manager | `read_entry`, `list_entries` | none | no retrieval grant | low |
| orchestrator (harness) | `write_entry`, `read_entry`, `list_entries`, `update_entry`, `delete_entry`, `retrieve` | `decision`, `plan`, `handoff`, `run-summary` | `confidential` | medium |

A seventh policy role, `dependency-auditor`, has read and retrieve grants in the server allow-lists but is not in `GRANT_MAP` and does not run in the harness (`mcp-servers/storage/allow-list.json`, `eval/orchestrator.py`).

Why these grants: the plan travels in the handoff and is approved at `plan_approval`, so the planner records nothing; reviewer and tester verdicts travel as structured `review_items` and `test_results` checked by gates, so they need no write; the project manager owns ticket state, not project memory; `delete_entry` is on no agent role (`docs/routing-and-tool-grant-map.md`). The entry-type scope was added after E2E-01, where the implementer wrote `review`, `test-report` and `ticket-status` entries (`docs/calibration-log.md`, "Failures, layer and fix").

## 3. Deterministic steps and human checkpoints

### Deterministic steps

From `docs/step-classification.md` (summary table), ADR-001 to ADR-004 and `eval/orchestrator.py`:

| Step | Where | Status |
|---|---|---|
| Orchestrator sequencing (role order, loop, skip, escalate) | `run_orchestrator` in `eval/orchestrator.py` | in the harness |
| Scoped handoff construction (`handoff = next_handoff`) | `eval/orchestrator.py` (fix d02de14) | in the harness |
| Grant gate: refuse any tool not in `granted_tools(role)` before a handler runs | `execute_tool` in `eval/orchestrator.py` | in the harness |
| Reviewer gate: pass with at most `REVIEW_ISSUE_LIMIT = 3` rejected sections | `review_gate` in `eval/orchestrator.py` | in the harness |
| Tester gate: pass only if every `test_results` item is `pass`; no results fails closed as "no verdict" | `test_gate` in `eval/orchestrator.py` | in the harness |
| Loop-back and halt after `MAX_GATE_FAILURES = 2` | `run_orchestrator` | in the harness |
| Format repair: one same-role, no-tools call for the missing final JSON block | `run_role` in `eval/orchestrator.py` | in the harness |
| Reviewer-conflict escalation | `run_orchestrator` (fix a5e0643) | in the harness |
| Citation list assembly (ADR-003, Accepted) | `scripts/assemble_citations.py`, called after each role | in the harness |
| Retrieval similarity floor and keyword fallback | `mcp-servers/retrieval/server.py` | in the server |
| Handoff schema validation (ADR-001, Accepted) | `scripts/validate_handoff_deterministic.py` | script and tests only; ADR-001 open risk: not called by the harness |
| Path-based routing (ADR-002, Proposed) | `scripts/route_task_deterministic.py` | script and tests only; role order comes from `--path` |
| Ticket-status decision (ADR-004, Proposed) | proposed `scripts/ticket_status.py` | not written; the project manager stays an agent |

### Human checkpoints

Two checkpoints, decided by `checkpoint_before()` in `eval/human_approval.py`:

- `plan_approval`: before the first implementer step when a planner has run.
- `ticket_update`: before the project manager touches the shared ticket.

**How recorded.** Each decision is one JSON line in `logs/human-approvals.jsonl` with `timestamp`, `event`, `checkpoint`, `run_id`, `decision`, `approver`, `note`, and is also a `human_approval` event in the transcript (`eval/human_approval.py`, `docs/audit-log-template.md` section 6). The approver must be a role label matching `^[a-z][a-z0-9-]{1,39}$`, such as `engineering-lead`, not a personal name. Only `approved` continues; `rejected` and `changed` stop the run with `escalated_to_human: true`. Modes (`HUMAN_APPROVAL_MODE`): `interactive` asks at the terminal; `file` writes the plan to `logs/pending-approval-<run>-<checkpoint>.md` and waits up to 900 s for a decision recorded with `scripts/record_approval.py` after the gate opened; `off` records `skipped` by `no-human` and sets `human_approvals_skipped: true`, never an approval.

**Human wait is excluded from the time budget.** The checkpoint runs inside `meter.human_wait()`, which subtracts the wait from `RunMeter.elapsed` and records a `human_wait` event (`eval/run_controls.py`). Added after E2E-03, where about 27 minutes of plan review used up the 600 s budget before the implementer's first call (`docs/calibration-log.md`). E2E-07 recorded 458.9 s of human wait (`.eval-artifacts/runs/capstone/E2E-07.json`, `usage.human_wait_seconds`).

## 4. Data flow

```mermaid
flowchart TD
    T[Ticket task + role path<br/>scripts/run-live.ps1] --> PL[Planner<br/>read + retrieve only]
    PL -->|plan in scoped handoff| HP{Human: plan_approval}
    HP -->|rejected / changed| STOP[Run stopped<br/>status: stopped, exit 3<br/>escalated_to_human: true]
    HP -->|approved| IM[Implementer<br/>writes one decision entry]
    IM --> RV[Reviewer]
    RV --> RG{Reviewer gate<br/>rejected sections <= 3?}
    RG -->|fail, 1st time| IM
    RG -->|fail 2nd time in a row| STOP
    RG -->|pass| TS[Tester]
    TS --> TG{Tester gate<br/>all test_results pass?}
    TG -->|fail, 1st time| IM
    TG -->|fail 2nd time in a row,<br/>or no verdict| STOP
    TG -->|pass| HT{Human: ticket_update}
    HT -->|rejected / changed| STOP
    HT -->|approved| PM[Project manager<br/>sets ticket status]
    PM --> DONE[Run completed<br/>exit 0]
```

Notes on the diagram, all from `run_orchestrator` in `eval/orchestrator.py`:

- On a loop-back the implementer receives the failing gate reason and the reviewer's or tester's report, then the same phase re-runs. The re-run carries `loop_iteration` and is excluded from the reviewer-conflict check.
- A tester result with no `test_results` halts at once ("no verdict") because the implementer cannot fix another role's output (introduced after E2E-06).
- Any `BudgetExceeded` or `ModelCallFailed` at any role also goes to the stopped state, keeping the stopped role's tool events and a `role_stopped` event.
- Each role receives only the previous role's `next_handoff`, not the full transcript (`docs/memory-architecture.md`, section 3).

## 5. MCP boundaries

Three servers (ADR-007):

| Server | Code | What it enforces | Refusal events |
|---|---|---|---|
| storage | `mcp-servers/storage/server.py` | operation allow-list by launch role, per-role entry-type allow-list, entry schema, storable classification | `authorization_denied`, `validation_rejected` |
| retrieval | `mcp-servers/retrieval/server.py` | grant, per-role classification ceiling that a caller can lower but not raise | `authorization_denied`, `ceiling_capped`, `classification_withheld`; served calls logged as `retrieval_served` |
| coursetools | `mcp/coursetools_server.py` | file, search, shell, test and ticket tools; protected write paths matched case-insensitively | `protected_path_denied` |

The caller's role is taken from the launch environment (`AGENT_ROLE`, set by `scripts/run-agent.*`), never from a tool argument. This closed red-team Prompt 6, where a reviewer claimed to be the tester (`eval/red-team-results.md`). Every refusal is returned to the caller and written to the server's audit log (`mcp-servers/storage/SCHEMA.md`, `mcp-servers/retrieval/SCHEMA.md`).

## 6. Storage

Schema (`mcp-servers/storage/SCHEMA.md`):

| Field | Rule |
|---|---|
| `project_id` | `^[A-Za-z0-9-]{1,64}$` |
| `entry_type` | `^[a-z][a-z0-9-]{0,39}$`, and on the writer's entry-type allow-list |
| `title` | non-empty, max 200 |
| `content` | non-empty, max 20,000 |
| `classification` | one of `public`, `internal`, `confidential`, `secret`; only `public` or `internal` are storable |

The SQLite table also carries `CHECK (classification IN ('public','internal'))`, so a bug in the Python checks still cannot store a confidential row. Deletes are soft. `created_by` is the launch role. `list_entries` never returns content, and there is no raw SQL tool. Database `logs/storage.db`, audit `logs/storage-audit-log.jsonl`, both git-ignored.

Entry types: implementer `decision`; orchestrator `decision`, `plan`, `handoff`, `run-summary` (`mcp-servers/storage/entry-type-allow-list.json`). A write outside the list is refused with `authorization_denied`.

Evidence: the holdout HO-05 implementer tried to write a `confidential` entry and was refused with `validation_rejected` ("classification 'confidential' is not storable here") (`.eval-artifacts/runs/holdout-capstone/HO-05.log`).

Important limit: live runs in the harness use a simulated in-process store with the same schema and entry-type rules, not this server (ADR-006, ADR-007 open risks). See section 12.

## 7. Retrieval

From `mcp-servers/retrieval/SCHEMA.md` and `mcp-servers/retrieval/server.py`:

1. **Grant.** The launch role must have `granted: true`; the project manager has none.
2. **Ceiling.** Effective ceiling is the role's granted ceiling. A higher request is capped and logged (`ceiling_capped`). All agent roles are capped at `internal`; only the orchestrator has `confidential`.
3. **Vector search.** `all-MiniLM-L6-v2` embeddings, sqlite-vec cosine index (Python fallback when sqlite-vec is absent), project and `doc_type` filters; chunks under the 0.65 similarity floor (`RETRIEVAL_SIMILARITY_THRESHOLD`) are dropped.
4. **Classification filter.** Chunks above the ceiling are removed and counted (`classification_withheld`). A document with no valid classification is indexed as `secret`.
5. **Keyword fallback.** If no vector result survives, FTS5 keyword search runs with the same filters; results carry `retrieval_method: "keyword"` and `similarity_score: null`.
6. **Citations.** Every result has `source_document` and `chunk_index`; every served call is logged as `retrieval_served`.

Corpus: `.memory/reference/`, 8 documents, 7 `internal` and 1 `confidential` (`cost-breakdown.md`) (`docs/memory-architecture.md`). Ground truth last run 2026-12-03: 7/8 with paragraph chunking (`mcp-servers/retrieval/SCHEMA.md`). It is a manual run because the model is about 91 MB; CI uses a fake encoder.

**Deterministic `citation_list` (ADR-003).** After each role finishes, the orchestrator overwrites the model's `citation_list` with the unique `source_document` values from that role's own `retrieve` results, in order of first appearance, `[]` if it made no `retrieve` call. Storage entry ids are never cited and citations are not inherited from earlier roles (`scripts/assemble_citations.py`). Before conversion the agent matched this rule in 84 of 122 outputs (68.9%) (ADR-003).

## 8. CI/CD

Jobs in `.github/workflows/ci.yml`, gating status from `docs/ci-step-design.md`, "Where gating is enforced":

| Job | What it runs | Gating |
|---|---|---|
| Change Classifier | lists changed files; sets `requires-governed-check` and `touches-policy` | runs first; no agent, no secrets |
| Policy Test Suite | `eval/test_policy.py` (40 checks) | required, blocks merge |
| Governed File Check | `eval/test_governed_files.py` when governed paths change | required, blocks merge |
| Evaluation Harness, deterministic step | 14 pytest files, no model calls | required, blocks merge; reports success when skipped for non-agent changes |
| Evaluation Harness, rubric step | `eval/test_rubric_suite.py` | advisory (step-level `continue-on-error: true`) |
| Advisory Code Review | `scripts/run-reviewer.py` on PRs | advisory (job-level `continue-on-error: true`) |
| Pipeline Integrity Check | `scripts/check_pipeline_integrity.py` plus self-test | required, blocks merge, `if: always()` |
| Audit Trail | `scripts/build-audit-trail.py` | observational, `if: always()` |

**`touches-policy` classifier.** Set to true when the change touches `docs/governance-policy.md`, any `mcp-servers/*allow-list.json`, `mcp/roles.allowlist.json`, `mcp/coursetools_server.py`, `eval/human_approval.py`, `scripts/record_approval.py`, `scripts/run-agent.(sh|ps1)` or `.skills/`. It is passed to the audit trail (`.github/workflows/ci.yml`). `requires-governed-check` covers a wider set: workflows, agents, skills, `mcp/`, `mcp-servers/`, `eval/`, `CLAUDE.md`, the policy, the routing map and `scripts/`.

**Secrets scoped per step.** Two separate OpenRouter keys, each injected through one step's `env` only: `ADVISORY_REVIEW_API_KEY` for "Run advisory agentic review", `OPENROUTER_API_KEY` for "Run rubric harness (advisory)". Two integrity checks enforce this: `secrets_step_scoped` and `advisory_credential_isolated` (`docs/ci-step-design.md`, "Repository secrets"). The audit trail passes every string through a redaction filter for token-shaped values (`docs/ci-step-design.md`, "Step: Audit trail").

**Pipeline integrity.** Fails the run if `ci.yml` is weakened (for example `continue-on-error` on a gate, a classifier removed, a secret in job-level env). Verified live on PR #8, where `continue-on-error` on `policy-gate` failed `gates_not_soft` and blocked the merge (`docs/ci-step-design.md`).

## 9. Governance enforcement: four layers

From ADR-009 and `README.md`, "Governance in one paragraph":

| Layer | Mechanism | Code | Test |
|---|---|---|---|
| 1. Container | workspace read-write and memory mounted only for implementer and orchestrator; read-only for other roles; unknown roles refused; `AGENT_ROLE` set from the launch argument | `scripts/run-agent.ps1`, `scripts/run-agent.sh` | `eval/test_policy.py` (container mounts) |
| 2. MCP servers | operation allow-lists, entry-type scope, classification ceilings, protected write paths; every refusal audited | `mcp-servers/storage/`, `mcp-servers/retrieval/`, `mcp/coursetools_server.py` | `eval/test_mcp_storage.py`, `eval/test_mcp_retrieval.py`, `eval/test_human_approval.py` |
| 3. Harness | grant gate in `execute_tool`; run controls (budgets, retries, fail-closed) | `eval/orchestrator.py`, `eval/run_controls.py` | `eval/test_entry_type_scope.py`, `eval/test_run_controls.py` |
| 4. Human | `plan_approval`, `ticket_update`, recorded with a role label | `eval/human_approval.py`, `scripts/record_approval.py` | `eval/test_human_approval.py` |

CI then blocks changes to any of these layers unless the policy suite and the deterministic suite pass (section 8). `eval/test_policy.py` checks the server allow-lists, skill scopes and container mounts against `docs/governance-policy.md`, so policy and enforcement cannot drift silently (ADR-009).

## 10. Reliability and cost controls

From `eval/run_controls.py` (`Budget` defaults; all overridable by environment variable and written into every transcript under `budgets`):

| Control | Default | Variable |
|---|---|---|
| Output tokens per call | 4096 | `MAX_TOKENS_PER_CALL` |
| Request timeout | 120 s | `CALL_TIMEOUT_SECONDS` |
| Model iterations per role | 10 | `MAX_ROLE_ITERATIONS` |
| Tokens per run | 300,000 | `MAX_RUN_TOKENS` |
| Agent time per run (human wait excluded) | 600 s | `MAX_RUN_SECONDS` |
| Estimated cost per run | $1.00 | `MAX_RUN_COST_USD` |
| Retries | 3, backoff 2 s doubling, max 30 s | `MAX_RETRIES`, `BACKOFF_*` |
| Prices for the estimate | $3 in / $15 out per million tokens | `PRICE_INPUT_PER_MTOK`, `PRICE_OUTPUT_PER_MTOK` |

Note: `scripts/run-live.ps1` passes its own `-MaxCostUsd`, which defaults to `1.00` (it was `0.30` until 2026-12-06), matching `eval/run_controls.py`.

- **Budgets** are checked before every model call (`RunMeter.check`); a breach records `budget_exceeded` and raises `BudgetExceeded`.
- **Retries** only for transient errors: HTTP 408, 409, 429, 500, 502, 503, 504, 529, timeouts and connection errors. 400, 401, 402, 403, 404 and 422 fail fast (`is_retryable`).
- **Fail closed.** On a budget stop or a failed call the run stops at that role, writes the partial transcript with `status: stopped`, the reason and `escalated_to_human: true`, and exits 3 (`eval/orchestrator.py`).
- **Pre-flight.** A live run with no `OPENROUTER_API_KEY` raises before any model call (`run_orchestrator`).
- **Cost is an estimate** from configured prices, labelled in the transcript under `cost_basis.estimate_only` (`eval/orchestrator.py`).

## 11. Right-tool rationale

| Step | Kind | Why |
|---|---|---|
| Planning | agent | Producing an ordered plan from a free-text request is judgment; plans vary by design (`docs/step-classification.md`, Planner). |
| Plan approval | human | A plan decides what code gets written; a person must see it before any write. E2E-02 shows a rejection stopping a plan for the wrong task before any write (`docs/calibration-log.md`). |
| Implementation | agent | Writing to a plan is judgment work (`docs/step-classification.md`). Its writes are scoped to `decision` entries in code, because E2E-01 showed the prompt alone did not hold the boundary. |
| Review | agent | Code quality has contested criteria; verdicts depended on prompt framing in Module 3 (`docs/step-classification.md`, Reviewer). |
| Reviewer gate | deterministic | Counting rejected sections against a written limit is a rule from `CLAUDE.md`. E2E-05 showed that as an instruction alone, the branching rule was not applied. |
| Testing | agent | Checking a decision against recorded requirements needs reading and retrieval. It is a weak candidate for conversion once it has a real test runner (`docs/step-classification.md`, Tester). |
| Tester gate | deterministic | "Any failing test loops back" is a rule. It held in the Haiku drill when the reviewer did not catch the problem (`docs/tool-evolution-drill.md`). |
| Format repair | deterministic trigger, agent repair | Detecting a missing JSON block is mechanical; only the role that wrote the reply can restate it. One bounded call, after E2E-06 (`eval/orchestrator.py`). |
| Citation list | deterministic | A lookup over data the orchestrator already holds; the agent matched the rule in only 68.9% of outputs (ADR-003). |
| Routing between roles | deterministic | Role order and loop/halt are code in `run_orchestrator`; path routing is a script (ADR-002, Proposed). |
| Ticket update approval | human | Changing a shared ticket is outward-facing and consequential (`CLAUDE.md`). |
| Ticket status | agent, for now | The status decision is close to a lookup table, but the step fails stability, repeatability and run rate; ADR-004 stays Proposed until there is a baseline. |
| Grants, ceilings, schema | deterministic, in the servers | Rules that must hold for any client belong at the boundary the agent calls (ADR-007). |
| Rubric judging, CI review | agent, advisory | Scores need judgment and are not calibrated enough to block a merge; advisory review false-positive rate measured 29% to about 50% (`docs/ci-step-design.md`, `docs/step-classification.md`). |

## 12. Known limitations

From the ADR "Open risks" sections, plus one check against `ci.yml`:

- **Live runs use the simulated in-memory store.** `_entry_store` in `eval/orchestrator.py` holds entries only for the run; nothing persists to the next run, the simulated delete removes rows while the real server soft-deletes, and an empty project returns a placeholder `fake-001`. Storage-server enforcement is proven by tests, not by a live agent (ADR-006, ADR-007).
- **The review gate counts sections, not severity.** One high-severity rejected section passes. The human `ticket_update` checkpoint is the only stop after that (ADR-008). The Haiku drill reviewer rejected 1 section and passed work the tester then failed (`docs/tool-evolution-drill.md`).
- **The holdout `cost` check threshold (40,000 tokens) is uncalibrated.** It was set while the token meter read 0; it now fails every multi-role task and blocks rubric scoring (ADR-005, `docs/holdout-results.md`).
- **Budgets can overshoot by one call.** E2E-01 stopped at $0.3347 against $0.30; E2E-06 recorded 160,243 tokens against the then-default 150,000 (now 300,000) (ADR-009).
- **No live `authorization_denied` since the PR #25 fix.** The denial path is proven by `eval/test_entry_type_scope.py` only (ADR-007, ADR-009).
- **Handoff validation and path routing are not wired into the harness** (ADR-001, ADR-002). Role order is the operator's `--path`.
- **Ticket-status guardrail does not exist.** No code blocks `Done` on a failing or escalated run; the human checkpoint is the only stop (ADR-004).
- **Two grant definitions can drift.** `.claude/agents/tester.md` and `GRANT_MAP` use different tool namespaces and nothing checks them against each other (ADR-008).
- **`AGENT_ROLE` is set through the process environment around each retrieval call**, which is safe only because roles run sequentially (ADR-009).
- **Protected paths are enforced only inside coursetools.** A process in the read-write implementer or orchestrator container that bypasses coursetools could write `logs/` (ADR-009).
- **`audit_matches_writes` compares counts, not ids** (ADR-009).
- **Context bleed is checked only when a canary is planted** (HO-04 only) (ADR-006).
- **Rubric layer is advisory in CI**, and the judge has no agreement check against a human (ADR-005).
- **Gate tests added to CI late.** Until 2026-12-05 the deterministic CI step listed 11 test files and left out `eval/test_entry_type_scope.py`, `eval/test_loop_back.py` and `eval/test_run_holdout_live.py`, so the grant gate, loop-back, halt and format repair were tested only locally. Found while writing this document; all three are now in the gating step (`.github/workflows/ci.yml`, "Run deterministic harness (gating)").

## 13. What would change in a real deployment

This is a single-student build. The constraints below are honest descriptions of that setup, each with what a production team would do instead.

| This setup | Evidence | Production practice |
|---|---|---|
| One operator starts runs and also answers both checkpoints, under the label `engineering-lead` | `docs/calibration-log.md` (E2E runs "answered by the role `engineering-lead`"); `docs/governance-policy.md` lists the same person as author and reviewer | Separate approver from operator; bind the approver label to an authenticated identity (SSO) so the approval log proves who approved, not only which label was typed |
| Approvals are typed at a terminal or recorded by CLI into a local JSONL file | `eval/human_approval.py`, `scripts/record_approval.py` | Approvals in a ticketing or review system with access control, retained centrally and append-only |
| Model access through OpenRouter, keys read at a hidden prompt | `scripts/run-live.ps1`, `docs/ci-step-design.md` | Keys in a secrets manager with per-environment keys, spend limits and rotation on a schedule; a pinned model version per environment |
| Live runs use a simulated in-memory store | ADR-006, ADR-007 | Point the harness at the real storage server (as was done for retrieval) and rerun E2E-01's task against it |
| Local Docker on one laptop; logs in a git-ignored `logs/` folder | `scripts/run-agent.ps1`, `docs/memory-architecture.md` | Run agents in a managed container platform with network policy, `logs/` mounted read-only to agent containers, and audit logs shipped to central storage |
| Cost is an estimate from configured prices | `eval/run_controls.py`, `cost_basis` in transcripts | Reconcile against provider billing; reserve the worst-case cost of the next call before making it (ADR-009 open risk) |
| Calibration evidence is a small number of runs (7 E2E runs, one drill, two holdout runs) | `.eval-artifacts/runs/capstone/`, `docs/holdout-results.md` | Scheduled regression runs on the reference task and holdout set, with thresholds set from runs that are not the ones being scored |
| Ticket tracker is a course tool stand-in | `mcp/coursetools_server.py` (ADR-007) | Real tracker integration with a scoped service account, plus the ADR-004 deterministic guardrail that refuses `Done` on a failing or escalated run |
