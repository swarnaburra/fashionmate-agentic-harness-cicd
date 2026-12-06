# Rubric Self-Check

Author: Swarna Burra. Updated 2026-12-06. Repository: `https://github.com/swarnaburra/fashionmate-agentic-harness-cicd`.

The Canvas grading rubric was not visible to the author, so this self-check maps the capstone brief's own sections (learning goals, the seven workstreams, required repository contents, ADRs, governance and safety, presentation, submission) to the evidence in the repository. The working tracker with the full history is `docs/capstone/rubric-coverage.md`. Status: **Met** (evidence linked), **Met with caveat** (evidence exists; the caveat is stated), **Pending** (not yet done, with the step that closes it).

## A. Learning goals

| Goal | Status | Evidence |
|---|---|---|
| Sandboxed, production-ready environment with filesystem, network and credential boundaries, forkable by a stranger | Met | `Dockerfile` (pinned Claude Code, auto-updater off, CPU-only PyTorch); `scripts/run-agent.ps1` / `.sh` (read-only workspace and no memory mount unless policy allows); keys read at a hidden prompt (`scripts/run-live.ps1`); fresh clone timed at 14.6 min with 261 tests passing (`README.md`, `docs/calibration-log.md` 2026-12-06) |
| Governed multi-agent system with scoped context, tools, permissions and audit trails | Met | `docs/governance-policy.md`; `eval/orchestrator.py` grant gate; `mcp-servers/storage/entry-type-allow-list.json`; audit logs per run (`.eval-artifacts/runs/capstone/*.log`); ADR-007, ADR-008, ADR-009 |
| Right-tool reasoning: agent vs deterministic vs human per step | Met | `docs/step-classification.md`; ADR-001 to ADR-004; `docs/architecture.md` section 11 |
| Measure impact: quality, review latency, defect rate, cycle time, cost vs baseline | Met with caveat | `docs/impact-report.md` section 2. Review latency and escaped defects use stated proxies (no production system) |
| Translate for audiences | Met (documents) / Pending (video, deck) | `docs/architecture.md`, `docs/impact-report.md`, `docs/runbook.md`, `docs/one-pager.md`; deck and video: step 11 |

## B. Workstreams

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Workflow, stakeholder, trigger, inputs, outputs, acceptance criteria, failure modes, demo plan, inventory | Met | `docs/capstone/00-scope-and-inventory.md` |
| 2 | Public repo, README run path under 15 minutes | Met | `README.md` basic path; measured 14.6 min (clone, build, tests) |
| 2 | Module 1 harness, PRD, rubric, baseline, iteration log | Met | `Dockerfile`, `docs/prd.md`, `eval/rubric.json`, `docs/capstone/module-1-baseline/`, `docs/iteration-log.md` |
| 2 | Versioned agents, at least two versioned skills, persistent memory layout | Met | `.claude/agents/*.md`, `skills/run-tests`, `skills/draft-pr-description`, `docs/memory-architecture.md`, ADR-006 |
| 3 | Orchestrator delegating to scoped subagents | Met | `eval/orchestrator.py`; E2E-07 ran all five roles to Done; HO-07 ran all five roles (crashed in Module 3) |
| 3 | Each subagent only the tools and context it needs | Met | `docs/routing-and-tool-grant-map.md` (synced 2026-12-05), `GRANT_MAP` plus grant gate, entry-type scope; E2E-04, E2E-05, E2E-07: exactly one implementer `decision` write |
| 3 | MCP storage and vector retrieval with schema, classification, citations, traceability | Met with caveat | `mcp-servers/storage/`, `mcp-servers/retrieval/`, ADR-007. Caveat: the harness uses a simulated in-memory store that mirrors the server's checks (ADR-006, ADR-007 open risks) |
| 3 | Retrieval ground truth and quality report | Met | `docs/retrieval-ground-truth.md`, `docs/retrieval-quality-report.md` |
| 4 | Holdout harness with deterministic checks and rubric scoring; results reported | Met with caveat | `eval/run_holdout.py`, `eval/run_holdout_live.py`, `docs/holdout-results.md` (86/98, rubric 26/32; caveat: the `cost` check threshold was set on a broken meter and is reported as failing, ADR-005) |
| 4 | Calibration log of evidence-driven changes | Met | `docs/calibration-log.md` (E2E-01..07, drill, holdout, fresh clone) |
| 4 | Role-to-tool matrix and governance policy | Met | `docs/governance-policy.md`, `docs/routing-and-tool-grant-map.md`, ADR-009 |
| 4 | CI/CD guardrails on prompt, skill, tool-contract and policy changes | Met | `.github/workflows/ci.yml` (change classifier, policy gate, governed-file gate, evaluation harness, pipeline integrity, advisory review, audit trail); gate tests added to the gating step 2026-12-05 |
| 5 | Every step classified agent / deterministic / human | Met | `docs/step-classification.md` |
| 5 | At least one conversion with before/after evidence and an ADR | Met | ADR-003 with measurements in `docs/calibration-log.md`; also ADR-001, ADR-002, ADR-004 |
| 6 | End-to-end run of agent + deterministic + human workflow | Met | `.eval-artifacts/runs/capstone/E2E-07.json` (completed, Done); E2E-01..06 record the path there |
| 6 | Reliability and cost controls | Met | `eval/run_controls.py` (timeouts, retries with backoff, fail-closed, per-call and per-run budgets, iteration cap, human wait excluded); loop-back halt; format repair; live evidence in E2E-01/03/04/06 and HO-05/07 |
| 6 | Tool-evolution drill | Met | `docs/tool-evolution-drill.md` (model swap to Haiku 5.5, caught by the test gate and halt rule) |
| 6 | Metrics vs Module 1 baseline | Met with caveat | `docs/impact-report.md` section 2 (proxies stated) |
| 7 | Architecture narrative, impact report, ADR package, one-pager, runbook | Met | `docs/architecture.md`, `docs/impact-report.md`, `docs/adr/`, `docs/one-pager.md`, `docs/runbook.md`; PDFs in `docs/submission/` |
| 7 | 5 to 10 minute video showing governance stopping an over-reaching agent | Pending | Step 11; script in `docs/submission/video-script.md` |
| 7 | Sanitization of secrets, PII, internal URLs, logs | Met | `docs/sanitization-note.md` (370 files scanned, no real secrets or PII; `logs/` ignored) |

## C. Required repository contents

| Item | Status | Evidence |
|---|---|---|
| Module 2: reflection log, memory architecture | Met | `docs/reflection-log.md`, `docs/memory-architecture.md` |
| Module 3: orchestration diagram, routing map, MCP config, schemas, retrieval report, harness, holdout, calibration log | Met | `docs/orchestration-diagram.md`, `docs/routing-and-tool-grant-map.*`, `.mcp.json`, `mcp-servers/*/schema.json`, `docs/retrieval-quality-report.md`, `eval/`, `docs/holdout-task-set.md`, `docs/calibration-log.md` |
| Module 4: governance policy, role-to-tool matrix, CI guardrails, audit log template, failure-mode playbook, decision matrix, conversion, ADR | Met | `docs/governance-policy.md`, `docs/routing-and-tool-grant-map.md`, `.github/workflows/ci.yml`, `docs/audit-log-template.md`, `docs/runbook.md` section 3 (failure-mode playbook), `docs/step-classification.md`, ADR-003 |
| Production-like integration with monitoring, reliability and cost controls, incident runbook | Met | `docs/runbook.md` (monitoring, playbook, escalation, deterministic fallback, rollback, key rotation, disk-full recovery); `eval/run_controls.py` |

## D. ADRs

| Required ADR | Status | File |
|---|---|---|
| Rubric design | Met | `docs/adr/ADR-005-rubric-design.md` |
| Memory layout | Met | `docs/adr/ADR-006-memory-layout.md` |
| MCP boundaries | Met | `docs/adr/ADR-007-mcp-boundaries.md` |
| Subagent scoping and routing | Met | `docs/adr/ADR-008-subagent-scoping-and-routing.md`, ADR-002 |
| Governance policy | Met | `docs/adr/ADR-009-governance-policy.md` |
| Agent-to-deterministic conversion | Met | ADR-001 to ADR-004 |
| Quality bar: context, decision, rejected alternatives with evidence, consequences, open risks | Met | Every ADR has an `Open risks` section and at least one rejected alternative citing logs, evals, cost or calibration |

## E. Governance and safety

| Requirement | Status | Evidence |
|---|---|---|
| Least privilege per role | Met | `docs/governance-policy.md`, grant gate, entry-type scope, container mounts |
| Enforcement in code, not only documents | Met | `eval/test_policy.py` (40), `eval/test_entry_type_scope.py`, `eval/test_loop_back.py`, MCP server tests, CI required checks |
| Audit: actions, tool calls, policy decisions, approvals, failures, retries, rollbacks | Met with caveat | Run `.log` files, `run_control_events`, human approvals in transcripts; rollbacks are a manual recorded step (`docs/runbook.md` section 6) |
| Escalation and rollback rules | Met | `docs/runbook.md` sections 4 to 6; halt-and-escalate in `eval/orchestrator.py` |
| Secrets, classification, citations, schema validation, red-team checks | Met | Repository secret scoped per step; classification ceilings; ADR-003 citations; ADR-001 validation; `eval/red-team-results.md` |

## F. Presentation and submission

| Item | Status |
|---|---|
| Slide deck PDF following the brief's 8-part flow | Pending (step 11) |
| 5 to 10 minute video, link viewable without access request, tested in a private window | Pending (step 11, recorded by the author) |
| PDFs: architecture, impact report and drill, one-pager, runbook, ADR package, rubric self-check, sanitization note | Met: `docs/submission/` |
| Public GitHub repository link | Met |

## Stretch goals met

Policy-test suite (`eval/test_policy.py`), red-team prompt set (`eval/red-team-prompts.md`, `eval/red-team-results.md`), custom MCP server (`mcp/coursetools_server.py`), deterministic loop-back gates with halt-and-escalate, and a measured tool-evolution drill.
