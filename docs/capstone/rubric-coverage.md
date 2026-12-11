# Capstone Requirement Coverage (working tracker; becomes the rubric self-check)

Author: Swarna Burra. Updated: 2026-12-03.

Every requirement written in the capstone assignment, mapped to where it is met. Status: **Done** (evidence exists and is linked), **Partial** (exists, needs work), **To do** (not started), with the step from `docs/capstone/00-scope-and-inventory.md` that closes it. When the Canvas grading rubric is added, each rubric criterion is mapped onto these rows.

## A. Learning goals

| Goal | Status | Evidence / step |
|---|---|---|
| Sandboxed, production-ready environment with filesystem, network and credential boundaries, forkable by a stranger | Partial | `Dockerfile` (pinned Claude Code, auto-updater off), `scripts/run-agent.*`, `eval/enforcement-verification.md`; README run path and fresh-clone test: step 9 |
| Governed multi-agent system with scoped context, tools, permissions and audit trails | Partial | `docs/governance-policy.md`, allow-lists, `eval/test_policy.py` (40), `docs/audit-log-template.md`, human approvals logged (step 4b); end-to-end proof in step 6 |
| Right-tool reasoning: agent vs deterministic vs human per step | Done | `docs/step-classification.md` (15 steps), ADR-001 to ADR-004 |
| Measure impact: quality, review latency, defect rate, cycle time, cost vs baseline | To do | Metrics plan in scope doc section 4; live runs: step 6; impact report: step 10 |
| Translate for audiences: walkthrough, architecture write-up, impact report, runbook, one-pager | To do | Step 10 and 11 |

## B. Workstreams

| # | Requirement | Status | Evidence / step |
|---|---|---|---|
| 1 | Workflow, delivery path, stakeholder, trigger, inputs, outputs, acceptance criteria, failure modes, demo plan, artifact inventory | Done | `docs/capstone/00-scope-and-inventory.md` (PR #18) |
| 2 | Public repo, README run path under 15 minutes | Partial | Step 9 |
| 2 | Module 1 harness, PRD, rubric, baseline, iteration log | Done | `Dockerfile`, `docs/prd.md`, `eval/rubric.json`, `docs/capstone/module-1-baseline/`, `docs/iteration-log.md` |
| 2 | Versioned agents, at least two versioned skills, persistent memory layout | Done | `.claude/agents/*.md` (versions 1.0.0 to 1.3.0); `skills/run-tests`, `skills/draft-pr-description` (1.1.0); `docs/memory-architecture.md` |
| 2 | Prompts, skills, tool contracts, memory rules, eval assets, policies, config versioned with the code | Done | All in git; CI governs changes to them |
| 3 | Orchestrator delegating to scoped subagents (planner, implementer, reviewer, tester, project manager) | Partial | `eval/orchestrator.py`, `.claude/agents/`; HO-07 crash fixed in the harness (step 5); five-role path still to run live: step 6 |
| 3 | Each subagent only the tools and context it needs | Done | `docs/routing-and-tool-grant-map.*`, `GRANT_MAP`, scoped handoffs (d02de14) |
| 3 | MCP storage and vector retrieval with schema, classification tags, citations, traceability | Done | `mcp-servers/storage/` and `mcp-servers/retrieval/` (SCHEMA.md, schema.json, allow-list); `eval/test_mcp_storage.py` (23), `eval/test_mcp_retrieval.py` (19); citations logged per served result |
| 3 | Retrieval ground truth and quality report | Done | `docs/retrieval-ground-truth.md`; `docs/retrieval-quality-report.md` re-run in this repo 2026-12-03 (7/8 paragraph, 6/8 semantic rejected, identical to Module 3); evidence `.eval-artifacts/retrieval/` |
| 4 | Holdout harness combining deterministic checks and rubric scoring | Done | `eval/run_holdout.py` with `eval/transcript_checks.py` (14 checks) and `eval/rubric_judge.py`; committed holdout re-scored in CI (83/84, same as Module 3); live rubric scores: step 6 |
| 4 | Calibration log showing changes driven by evidence | Done | `docs/calibration-log.md` |
| 4 | Role-to-tool matrix and governance policy (least privilege, justification to widen, data classification) | Done | `docs/governance-policy.md`, `docs/routing-and-tool-grant-map.md` |
| 4 | CI/CD guardrails: prompt, skill, tool-contract and policy changes must pass eval or policy tests | Done | `.github/workflows/ci.yml` (4 required checks, integrity 12 checks), `docs/ci-step-design.md` |
| 5 | Every step classified agent / deterministic / human | Done | `docs/step-classification.md` |
| 5 | At least one conversion with before/after evidence (latency, cost, predictability, maintainability, audit clarity) and an ADR | Done | ADR-003 (Accepted), measurements in `docs/calibration-log.md` |
| 6 | End-to-end run of agent + deterministic + human workflow on representative data | To do | Step 6 (needs credit) |
| 6 | Reliability and cost controls (timeouts, retries, fallbacks, rate limits, iteration guards, per-call and per-workflow budgets) | Done (unit-tested) | `eval/run_controls.py`, 27 tests (PR #19); live proof in step 6. Rate limiting is handled as retry-with-backoff on HTTP 429 |
| 6 | Tool-evolution drill (what broke, what improved, what the harness caught, fix, result) | To do | Step 7 (needs credit) |
| 6 | Metrics vs Module 1 baseline | To do | Step 6, then impact report |
| 7 | Architecture narrative, impact report, ADR package, one-pager, runbook | To do | Step 10 |
| 7 | 5 to 10 minute video showing governance stopping an over-reaching agent | To do | Step 11 |
| 7 | Sanitization of secrets, PII, internal URLs, logs | Partial | `logs/` ignored; full scan: step 10 |

## C. Required repository contents (Module evidence)

| Item | Status | Evidence / step |
|---|---|---|
| Module 2: reflection log entries that led to concrete updates | Done | `docs/reflection-log.md` (15 entries, 13 applied) |
| Module 2: memory architecture notes | Done | `docs/memory-architecture.md` |
| Module 3: orchestration diagram, routing map, MCP config, schemas, retrieval report, harness, holdout, calibration log | Done | All present and working in this repo: servers (step 4b), retrieval re-run, holdout runner (step 5) |
| Module 4: governance policy, role-to-tool matrix, CI guardrails, audit log template, failure-mode playbook, decision matrix, conversion, ADR | Partial | All present except a failure-mode **playbook** (risks are in `docs/near-miss-risks.md`; actions go in the runbook, step 10) |
| Production-like integration with monitoring, reliability controls, cost controls, incident runbook | Partial | Controls done; integration run: step 6; runbook: step 10 |

## D. ADRs required

| ADR | Status |
|---|---|
| Rubric design | To do (step 8) |
| Memory layout | To do (step 8) |
| MCP boundaries | To do (step 8) |
| Subagent scoping and routing | Partial: ADR-002 covers deterministic routing; scoping still needed (step 8) |
| Governance policy | To do (step 8) |
| Agent-to-deterministic conversion | Done: ADR-003 (Accepted), plus ADR-001, ADR-002, ADR-004 |
| Quality bar: context, decision, rejected alternatives, evidence, consequences, **open risks**; at least one rejected alternative citing logs, evals, cost or calibration | Check at step 8: existing ADRs need an explicit "Open risks" section |

## E. Governance and safety

| Requirement | Status | Evidence / step |
|---|---|---|
| Least privilege per role (tools, skills, classification, autonomy) | Done | `docs/governance-policy.md` |
| Enforcement in code, not only documents | Done | Allow-lists, container mounts, skill scopes tested, CI required checks, integrity check |
| Audit: agent actions, tool calls, policy decisions, human approvals, failures, retries, rollbacks | Partial | Tool calls, denials, schema rejections, served retrievals with citations, failures, retries and human approvals logged; rollbacks not yet: runbook (step 10) |
| Escalation and rollback rules | Partial | Fail-closed stop escalates; reviewer-conflict escalation; rollback in runbook: step 10 |
| Secrets handling, data classification, retrieval citations, schema validation, red-team / bypass checks | Done | Repository secrets per step; ceilings; ADR-003; ADR-001; `eval/red-team-results.md` |

## F. Presentation requirements (video)

| Requirement | Status |
|---|---|
| First minute: workflow, stakeholder, baseline problem, expected value | To do (step 11) |
| Repo structure and README fork path | To do |
| Containerized harness and end-to-end run | To do |
| Delegation, scoped grants, MCP storage or retrieval, one evaluation result | To do |
| Governance stopping an over-reaching agent | To do (red-team prompts ready: `eval/red-team-prompts.md`) |
| Decision matrix and deterministic conversion | To do |
| Baseline vs after metrics and drill summary | To do |
| No secrets, customer data, internal URLs | To do (sanitization pass) |

## G. Submission files

| File | Status |
|---|---|
| GitHub repo link (public) | Ready: `https://github.com/swarnaburra/fashionmate-agentic-harness-cicd` |
| Video link (viewable without access request) | To do |
| PDFs: architecture write-up, impact report + drill, one-pager, runbook, ADR package, rubric self-check, sanitization note | To do (step 10) |
| Slide deck PDF | To do (step 11) |

## H. Second pass: items in the brief not covered above (added 2026-12-03)

The Canvas rubric was not visible to me, so this pass maps the brief's own "Project Scoring Criteria" (two sections: Project Evidence and Presentation Quality) and every remaining sentence of the brief.

| Requirement (brief section) | Status | Evidence / step |
|---|---|---|
| Job-seeker path: document constraints honestly and explain what would change in a real deployment (Delivery Path) | To do | New section in the impact report and architecture write-up: step 10 |
| Required metrics: use the best proxy when a metric cannot be measured, and explain the proxy (Evaluation and Impact) | Partial | Proxies listed in scope doc section 4; explanation in the impact report: step 10 |
| Holdout-set **results** reported, not only the set (Evaluation and Impact) | To do | Step 5 fixes `eval/run_holdout.py`; results in step 6 |
| Run evidence connects every claim to a run: logs, transcripts, commits, eval outputs (Evaluation and Impact) | Partial | `.eval-artifacts/runs/`, CI audit trails, calibration log; every number in the write-ups must cite one: step 10 |
| Architecture write-up covers workflow, roles, deterministic steps, human checkpoints, data flow, MCP boundaries, storage, retrieval, CI/CD, governance enforcement (Architecture) | To do | Use this list as the write-up outline: step 10. Existing input: `docs/orchestration-diagram.md` |
| Right-tool rationale: **why** for every major step (Architecture) | Done | `docs/step-classification.md` |
| Monitoring in the production-like integration (Required Repository Contents) | Partial | Run controls events, transcript `status`, CI audit summary; describe as the monitoring layer in the runbook: step 10 |
| Escalation rule: when to **fall back to deterministic behavior** (Governance) | Partial | Deterministic router and validator exist (ADR-002); write the fallback rule into the runbook: step 10 |
| Container boundaries: filesystem, network, credential, explicit (Required Repository Contents) | Done | `scripts/run-agent.ps1` (`--network agent-internal`, read-only mounts per role), `Dockerfile`, `eval/enforcement-verification.md` |
| Quality rubric with scoring guide and thresholds (Module 1 evidence) | Done | `eval/rubric.json` (`overall_pass_threshold` 12, per-dimension threshold 3), `docs/capstone/module-1-baseline/rubric.md` |
| Orchestration diagram (Module 3 evidence) | Done | `docs/orchestration-diagram.md`, `docs/orchestration-diagram-ascii.md` |
| README: prerequisites, environment variables, example commands; remove stale course sections (Slack, Gmail, Module 4.2 header) that confuse a stranger | Partial | README has a FashionMate quick start but still carries older course text: step 9 |
| Fresh clone or fork runs the basic path (Phase 2) | To do | Step 9, timed, result written in README |
| Stretch already met: policy-test suite, red-team prompt set, custom MCP server | Done | `eval/test_policy.py`, `eval/red-team-prompts.md`, `mcp/coursetools_server.py`. Mention in the self-check |
| Presentation Quality: narrative structure and visual design of the deck and video | To do | Follow the brief's 8-part flow (problem, architecture, live run, governance, evaluation, right-tool, impact, operations): step 11 |
| Video hosted outside Canvas, link tested in a private browser window, 5 to 10 minutes | To do | Step 11 |
| One-pager written for a non-engineer (business case, not jargon) | To do | Step 10 |
| Rubric self-check PDF maps to the Canvas rubric | To do | Built from this file at step 10; if the Canvas rubric stays hidden, map to the brief's two sections and its seven scoring clarifications |

## Summary

74 rows: 27 Done, 1 Ready, 15 Partial, 30 To do, 1 check pending (ADR quality bar). Items surfaced by the checks: a failure-mode **playbook** and a **deterministic fallback rule** (both in the runbook), an **"Open risks"** section in every ADR, **rollback** logging, a **real-deployment differences** section, explained **metric proxies**, **holdout results**, and a **README cleanup** of older course sections.
