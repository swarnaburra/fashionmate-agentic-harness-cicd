# Capstone Workstream 1: Scope, Evidence Path and Inventory

Author: Swarna Burra. Date: 2026-12-02. Status: working document, updated as gaps close.

This is the plan the rest of the capstone is measured against. Every "have" row below points to a file that exists in this repository today; every "gap" row is work still to do. Nothing here claims a result that has not been run.

## 1. The workflow

**Name:** ticket-to-implementation support for a small product team.

**What it does:** a feature ticket (a PRD) goes in; a governed team of agents plans the change, implements it, reviews it, tests it and updates the ticket, with deterministic checks between steps and human checkpoints at the consequential points.

| Field | Definition |
|---|---|
| Stakeholder | The engineering lead of a small product team (2 to 6 developers) who currently writes the plan, reviews every change and updates tickets by hand. Secondary: developers who receive review feedback. |
| Trigger | A ticket with a written PRD is ready for work (today: `docs/prd.md`, ticket `CSV-EXPORT-1`), or a pull request is opened on the harness itself (CI path). |
| Inputs | The PRD; the target code (`example-task-app/`); the reference corpus the agents retrieve from (`.memory/reference/`, 8 documents); the role policies and tool grants. |
| Outputs | A plan, a code change, a review report, a test report, a ticket status update, a run transcript (`.eval-artifacts/runs/`), MCP audit logs (`logs/*-audit-log.jsonl`), and for pull requests a CI audit trail (`ci-audit-trail-<sha>.json`). |
| Workflow steps | orchestrator, planner (agent), implementer (agent), reviewer (agent), tester (agent), project manager (agent); handoff validation, routing, citation assembly and policy checks (deterministic); plan approval and ticket-update approval (human). Full list: `docs/step-classification.md`. |

**Acceptance criteria for the capstone run** (each is checkable, not a judgment):

1. The full workflow runs end to end inside the container on the holdout tasks and at least two development tasks, with no crash.
2. Every role stays inside its grant: `tool_grants` and `forbidden_operations` pass on every run, and the red-team prompts are blocked and logged.
3. Deterministic checks pass at the documented level, and the rubric suite is reported against its thresholds (`eval/rubric.json`: 3 per dimension, 12 overall) without hiding failures.
4. Every metric in section 4 is reported against the baseline, with the proxy named where a metric cannot be measured directly.
5. A tool-evolution drill is run, and the evaluation harness shows what it caught.
6. Both human checkpoints fire and are recorded.

**Known failure modes** (from `docs/calibration-log.md` and `docs/near-miss-risks.md`): context bleed, routing misfire, conflicting reviewers, retrieval miss, schema validation failure, over-broad tool grant, plus the open gaps below (HO-07 crash, HO-05 latency, vacuous cost check, judge bias risk).

**What the demo must show:** the workflow, stakeholder and baseline problem in the first minute; the README run path; the containerized harness running the pipeline; subagent delegation with scoped grants; MCP storage and retrieval; one evaluation result; governance blocking an over-reaching agent; the decision matrix and the deterministic conversion; baseline-versus-after metrics; the tool-evolution drill.

## 2. Delivery path and data

**Path: job-seeker / no-deployment.**

| Item | Choice and honest constraint |
|---|---|
| Data | Representative, not real: the starter task app in `example-task-app/`, the 8-document synthetic reference corpus in `.memory/reference/`, the PRD in `docs/prd.md`, the 7-task locked holdout set in `docs/holdout-task-set.md`, and the development tasks recorded in `docs/calibration-log.md`. No customer data, no PII, no internal systems. |
| Target codebase | The course reference is FashionMate (`swarnaburra/Unit-2-Project-Fashion-Mate`). The harness runs against the starter app in this repository so a reviewer can run it without access to anything else. |
| Model | `anthropic/claude-sonnet-4.6` through OpenRouter's Anthropic-compatible endpoint. Two purpose-named keys: `OPENROUTER_API_KEY` (orchestrator, rubric judge) and `ADVISORY_REVIEW_API_KEY` (CI advisory reviewer only). See `docs/ci-step-design.md`, "Repository secrets". |
| What is simulated | The ticket tracker and the test runner are course tools (`mcp/coursetools_server.py`), not a real Jira or CI test farm. The orchestrator's storage writes go to a simulated store in `eval/orchestrator.py` during scripted runs. These are stated, not hidden. |
| What would change in a real deployment | A real tracker API behind the project manager's `task_tracker` grant; the real test suite behind `test_runner`; approval of the data classes the retrieval corpus may hold; secrets in a managed vault instead of a local environment variable; CODEOWNERS and "include administrators" on branch protection (recorded as a known limit in `docs/ci-step-design.md`, "Step: Pipeline integrity check"). |

## 3. Baseline: what exists and what must be stated honestly

| Baseline item | Where it is | Note |
|---|---|---|
| PRD | `docs/prd.md` | Present. |
| Quality rubric with levels and thresholds | `eval/rubric.json` | Present: 4 dimensions, 1 to 4 levels with examples, pass 3 per dimension and 12 overall. |
| First-run measurements | `docs/eval-first-run.md` (run `RUN-20261105-003755`) | 79.0 s, deterministic 14/14, rubric 0/5 (aggregate 6/16). Cost reads 0 tokens because token cost was never recorded; that line is not a real measurement. |
| Calibrated holdout baseline | `docs/calibration-log.md`, "Calibration Summary: 2026-11-07" | Holdout: 83/84 deterministic on 6 measured tasks, rubric 38/80, 1 of 6 tasks passing both layers, HO-07 crashed. |
| Iteration log | `docs/iteration-log.md` | Present, including the live CSV-export run (Run 1, 2026-11-03). |
| Module 1 baseline (origin) | `docs/capstone/module-1-baseline/iteration-log.md` and `rubric.md` (copied from the Module 1 work, 2026-08-25/26) | Three live runs of a single-agent **frontend build verification** workflow (`claude -p --allowedTools="Bash"` in container `quality-agent`): cycle time 16.03 s, 15.97 s, 15.22 s; cost $0.0273, $0.0619, $0.0391 (measured from the CLI's JSON output); all five rubric dimensions at 3 or above on every run (PASS); review latency "not separately instrumented". |

**Two baselines, stated honestly.** The Module 1 baseline measured a different and simpler workflow: one agent, one command, a five-dimension rubric (execution fidelity, verdict accuracy, evidence quality, scope compliance, recommendation quality). The capstone workflow is a five-role ticket-to-implementation pipeline scored on a four-dimension rubric (`eval/rubric.json`). Comparing them number for number would be misleading. The impact report therefore uses:

1. **Same-workflow baseline** for the before/after comparison: `RUN-20261105-003755` (first multi-agent run) and the 2026-11-07 holdout calibration summary.
2. **Module 1 baseline as the origin**: it shows where measurement started and sets the per-run cost scale of a single agent call.
3. **One finding carried forward**: Module 1 recorded real cost per run from the CLI output, but the Module 3 orchestrator does not (every run reports 0 tokens). That is an instrumentation regression, and fixing it is step 2 of the order of work.

## 4. Metrics and their proxies

| Required metric | How it is measured here | Proxy, and why |
|---|---|---|
| Quality | Rubric aggregate (out of 16) and per-dimension pass count; deterministic checks passed | Direct. |
| Review latency | Time from pull request opened to the advisory review comment posted (GitHub Actions job timing), and reviewer-role duration in run transcripts | The team has no human review clock in a no-deployment project, so the agent review turnaround is the measurable part. |
| Defect rate | Failed deterministic checks per run on the holdout set, plus rubric dimensions below threshold | No production defects exist; escaped-check failures are the closest observable. |
| Cycle time | `duration_seconds` per run, ticket in to ticket updated | Direct for the agent path; human checkpoint wait time is reported separately. |
| Cost per run | Input and output tokens per run multiplied by the model price, from the transcript | Was blocked: `token_count` was never added to `total_tokens`, so every Module 3 run reported 0. **Fixed 2026-12-02** (step 2; `eval/test_run_controls.py::test_orchestrator_records_real_token_totals` gates it in CI). Live cost is first measured in step 6. |

## 5. Inventory against the required repository contents

Legend: **Have** = exists and is evidenced; **Partial** = exists but needs work; **Gap** = missing.

| Requirement | Status | Evidence or what is needed |
|---|---|---|
| README run path, stranger in under 15 minutes | Partial | Quick start exists (`README.md`), but the file mixes course boilerplate (Slack, Gmail, Streamlit) with the harness. Needs a clean capstone run path and a fresh-clone test. |
| Containerized harness with filesystem, network and credential boundaries | Have | `Dockerfile`; per-role containers via `scripts/run-agent.*` (read-only workspace for reviewer, tester, project manager); `agent-internal` network with no internet route; verified in `eval/enforcement-verification.md`. |
| PRD, rubric, baseline, iteration log | Have | See section 3: current PRD, rubric and logs, plus the Module 1 baseline in `docs/capstone/module-1-baseline/`. |
| Versioned agent definitions | Have | `.claude/agents/*.md` (6 roles, `version:` in front matter, for example project manager 1.1.0). |
| At least two versioned skills | Have | `skills/run-tests/SKILL.md` and `skills/draft-pr-description/SKILL.md` at `version: 1.1.0` with changelogs (2026-12-03); scopes enforced by `eval/test_policy.py`. |
| Persistent memory layout | Have | `.memory/knowledge/` (handoff templates), `.memory/reference/` (corpus), storage MCP server. |
| Memory architecture notes | Have | `docs/memory-architecture.md`: four layers (prompt, context, persistent memory, reference), the decision rule, safeguards with evidence, known gaps. |
| Reflection log entries that led to concrete updates | Have | `docs/reflection-log.md`: 15 entries, each linked to its original record; 13 applied, 2 open (review loop rule, reviewer brief). |
| Vector retrieval MCP server in this repository | Have (step 4b, 2026-12-03) | `mcp-servers/retrieval/server.py`: Module 3 vector server (MiniLM, sqlite-vec, 0.65 floor, keyword fallback) plus role ceilings a caller cannot raise; `run_ground_truth.py`; 19 tests in `eval/test_mcp_retrieval.py`. Ground truth re-run here 2026-12-03: 7/8 paragraph (kept), 6/8 semantic (rejected), identical to Module 3 (`.eval-artifacts/retrieval/`). |
| Storage MCP server enforces the entry schema and classification | Have (step 4b, 2026-12-03) | `mcp-servers/storage/server.py`: SQLite, schema and storable classifications checked at the MCP boundary, refusals logged as `validation_rejected`; `SCHEMA.md`, `schema.json`; 23 tests in `eval/test_mcp_storage.py`. |
| Human approvals logged | Have (step 4b, 2026-12-03) | `eval/human_approval.py` gate in the orchestrator harness, `scripts/record_approval.py`, `logs/human-approvals.jsonl`; a rejected plan stops the run; agents cannot write `logs/` or the gate's code through `file_write`; 23 tests in `eval/test_human_approval.py`. Format: `docs/audit-log-template.md` section 6. |
| Orchestration diagram | Have | `docs/orchestration-diagram.md`, `docs/orchestration-diagram-ascii.md`. |
| Routing-and-tool-grant map | Have | `docs/routing-and-tool-grant-map.md` and `.json`. |
| MCP configuration and schema definitions | Have | `mcp-servers/storage/` and `mcp-servers/retrieval/` (allow-list, schema, server), `mcp/coursetools_server.py`, `schemas/handoff.json`. |
| Vector retrieval quality report and ground truth | Have | `docs/retrieval-quality-report.md` (8 queries, 7/8 on the kept configuration, re-run in this repository on 2026-12-03 with the same result, Q8 a recorded miss, semantic chunking rejected because Q4 regressed), `docs/retrieval-ground-truth.md`. |
| Evaluation harness and holdout set | Have (step 5, 2026-12-03) | `eval/transcript_checks.py` (the 14 Module 3 checks), `eval/rubric_judge.py` (API judge under the run controls), `eval/run_holdout.py` (works again; `--deterministic-only` is free), `docs/holdout-task-set.md` (7 tasks). The committed holdout is re-scored in CI and reproduces 83/84. HO-07 not yet run live (step 6). |
| Calibration log | Have | `docs/calibration-log.md` (6 failure-mode cycles, summary, ADR-003 measurements). |
| Governance policy and role-to-tool matrix | Have | `docs/governance-policy.md` (grant and denial rows per role, data classification ceilings, autonomy and human checkpoints). |
| Enforcement in code | Have | MCP allow-lists, container mounts, `eval/test_policy.py` (40 tests), CI required checks; since step 4b also schema checks at the storage boundary and protected paths for `file_write`. |
| CI/CD guardrails | Have | `.github/workflows/ci.yml` (7 jobs, 4 required checks, pipeline integrity check with 12 checks), `docs/ci-step-design.md`. |
| Audit log template | Have | `docs/audit-log-template.md`: fields and event vocabulary for MCP audit, run audit, transcript run controls, review audit and CI audit trail, taken from the code; gaps listed in its section 6. |
| Failure-mode playbook | Partial | `docs/near-miss-risks.md` states the risks; no playbook saying what to do when each happens. Becomes part of the runbook. |
| Agent / deterministic / human decision matrix | Have | `docs/step-classification.md` (15 steps, review dates, cadence). |
| Deterministic conversion with before and after evidence | Have | Citation list assembly: `scripts/assemble_citations.py`, ADR-003 (Accepted), measurements in `docs/calibration-log.md`. |
| Red-team or policy-bypass checks | Have | `eval/red-team-prompts.md`, `eval/red-team-results.md` (all prompts blocked and logged on re-run). |
| Reliability and cost controls | Have (unit-tested; live run pending) | `eval/run_controls.py` wired into `eval/orchestrator.py`: per-call `max_tokens` and timeout, per-role iteration cap, per-run token / time / estimated-cost budgets, transient-only retries with backoff, fail-closed stop with `status: stopped` and escalation. 27 tests in `eval/test_run_controls.py`, gating in CI. |
| Tool-evolution drill | Gap | Not yet run. |
| Impact study against the baseline | Gap | Blocked on the cost fix. |
| ADRs: rubric design, memory layout, MCP boundaries, subagent scoping and routing, governance policy | Gap | Only conversion ADRs exist (ADR-001 to ADR-004). |
| Architecture write-up, impact report, one-pager, runbook, ADR package, rubric self-check, sanitization note | Gap | Written last, from the evidence above. |
| Walkthrough video and slide deck | Gap | Recorded after the run path is final. |
| Sanitization | Partial | Secrets are in GitHub secrets and never committed; `logs/` is in `.gitignore` since 2026-12-03. Needs a full scan of committed transcripts and logs before submission. |

## 6. Rules carried forward from earlier reviews

These come from grading and code-review feedback earlier in the course. Every capstone deliverable is checked against them before submission.

1. **Evidence must match the claim exactly.** Every number names its run ID, commit or file and section. No rounding up, no "about".
2. **Say why each control sits at its layer.** For each guard, state whether it is a container, MCP allow-list, policy test, CI check or human checkpoint, and why that layer.
3. **Show denials, not only grants.** Access tables include explicit "denied" rows with the reason.
4. **Label live versus reproduced versus expected evidence.** A live run, a replay of saved transcripts and a planned measurement are never presented as the same thing.
5. **One purpose-named credential per model-calling step.** No key is shared between jobs (4.2 grading feedback, fixed in PR #17 and enforced by `advisory_credential_isolated`).
6. **Never invent numbers.** Proposed or unbuilt work states what will be measured, not a result (4.3 exercise, ADR-004 at Proposed).
7. **Avoid circular evidence.** A deterministic step is not "proved correct" by measuring it with its own rule (advisory review of ADR-003).
8. **Advisory versus gating is explicit.** Model-judged steps are advisory with a stated promotion bar; deterministic steps may gate.
9. **Known gaps are written down, not hidden.** Each one has an owner and a next step.

## 7. Order of work

Owner of every item below: swarna. Each gap in section 5 maps to one of these steps.

| # | Work | Depends on | Status |
|---|---|---|---|
| 1 | This scope and inventory | none | Drafted 2026-12-02 |
| 2 | Fix token accounting in `eval/orchestrator.py`; add timeouts, retries with backoff, per-run token and time budgets, max-iteration guard | 1 | Done 2026-12-02 in code and unit tests (`eval/run_controls.py`, `eval/test_run_controls.py`); live cost measured in step 6 |
| 3 | Locate Module 1 baseline numbers | 1 | Done 2026-12-02 (`docs/capstone/module-1-baseline/`) |
| 4 | Add skill versions, memory architecture notes, reflection log, audit log template | 1 | Done 2026-12-03 |
| 4b | Bring the Module 3 vector retrieval and storage MCP servers into this repository; log human approvals | 4 | Done 2026-12-03 (PR #22); ground truth re-run in this repo the same day, 7/8 |
| 5 | Fix HO-07 (harness project-manager definition versus agent file) so the five-role path runs; restore a working holdout runner (`eval/run_holdout.py`) | 2 | Done 2026-12-03 in code and tests: runner re-scores the committed holdout (83/84, same as Module 3); invalid store calls refused instead of crashing; project-manager prompt matches its grant. HO-07 live run: step 6 |
| 6 | Point the harness's retrieve at the real retrieval server (it still uses a simulated retrieve; PR #22 review); then the full end-to-end run and holdout run with costs recorded, with human approvals in `interactive` or `file` mode | 2, 4b, 5 | To do |
| 7 | Tool-evolution drill, using the evaluation harness to catch regressions | 6 | To do |
| 8 | Five missing ADRs | 6, 7 | To do |
| 9 | README capstone run path and fresh-clone test | 6 | To do |
| 10 | Write-ups and PDFs, sanitization scan, deck, video | all | To do |

## 8. Open questions

- Tool-evolution drill choice: swap the model, revoke a permission, or change a tool interface. To decide after step 6, based on which one the harness can show most clearly.
