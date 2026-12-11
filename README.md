# FashionMate Agentic Harness + CI/CD

A governed multi-agent workflow for the **FashionMate** web app (Spring Boot + React, `swarnaburra/Unit-2-Project-Fashion-Mate`), built for LaunchCode's Agentic Engineer capstone. An orchestrator delegates one ticket through five scoped subagents (planner, implementer, reviewer, tester, project manager), with deterministic gates, two human checkpoints, MCP storage and retrieval with classification ceilings, run budgets, an evaluation harness, and CI/CD that blocks policy, prompt and tool-contract changes that fail their tests.

**The workflow:** a ticket (reference ticket: `CSV-EXPORT-1`, "export tasks to CSV", `docs/prd.md`) goes planner → *human plan approval* → implementer → reviewer gate → tester gate → *human ticket approval* → project manager. A failing gate sends the work back to the implementer; the same gate failing twice stops the run and hands it to a human.

**Best evidence to look at first**

| What | Where |
|---|---|
| A completed governed run (ticket set to Done, tester 29/29 pass) | `.eval-artifacts/runs/capstone/E2E-07.json` |
| An over-reaching agent, and the governance that now stops it | `.eval-artifacts/runs/capstone/E2E-01.json`, `eval/test_entry_type_scope.py`, ADR-007 |
| Every live run, what it revealed and the fix | `docs/calibration-log.md` (2026-12-05 sections) |
| Holdout results | `docs/holdout-results.md` |
| Tool-evolution drill (model swap) | `docs/tool-evolution-drill.md` |
| Decisions | `docs/adr/ADR-001` to `ADR-009` |
| Governance policy and role-to-tool matrix | `docs/governance-policy.md`, `docs/routing-and-tool-grant-map.md` |
| Which steps are agent, deterministic or human, and why | `docs/step-classification.md` |

## Prerequisites

- Docker Desktop (Windows, macOS or Linux), about 20 GB free disk for the image.
- Git.
- Optional, only for live runs: an OpenRouter API key with a few dollars of credit. Everything in the basic path below runs **without a key and without spending anything**.

## Basic path (about 15 minutes, no API key, no cost)

```bash
git clone https://github.com/swarnaburra/fashionmate-agentic-harness-cicd.git
cd fashionmate-agentic-harness-cicd
docker build -t agentic_engineer_4 .          # the longest step (about 5-10 minutes)
docker run -it --rm -v "${PWD}:/workspace" agentic_engineer_4
```

Inside the container (prompt `ai-course:/workspace#`):

```bash
pytest eval/ -q                                # ~260 tests: policy, MCP servers, gates, run controls
pytest eval/test_policy.py -q                  # the 40 governance checks on their own
python3 eval/run_holdout.py .eval-artifacts/runs/holdout-capstone --deterministic-only   # re-score the committed holdout run
python3 -m json.tool .eval-artifacts/runs/capstone/E2E-07.json | less          # read the completed run
exit
```

What you should see: all tests pass; the holdout re-score prints `Deterministic checks: 86 / 98`, the same as `docs/holdout-results.md`.

**Measured fresh-clone time (2026-12-06, Windows 10 laptop, Docker Desktop, empty build cache):** clone to image built **14.1 minutes** (from the image's `Created` time minus the clone folder's creation time), then `pytest eval/ -q` **261 passed in 17.4 s**, so about **14.6 minutes** for clone, build and tests. Wall-clock including pauses between commands was 32 minutes. Almost all of the time is the first `docker build` downloading Python packages, so it depends on your connection; later builds reuse the cache. The first attempt on the same laptop failed with a full disk because `sentence-transformers` pulled the CUDA build of PyTorch (several GB); the `Dockerfile` now installs the CPU-only wheel first.

The `docker run` line works as written in Windows PowerShell, macOS and Linux shells. Run `git` and `docker` commands on your machine, and `pytest` / `python3` inside the container.

## Live runs (costs credit)

Live runs call a model through OpenRouter. The scripts read the key at a hidden prompt, pass it to the container by name only, and never write it to a file, transcript or command line.

```powershell
# One end-to-end run with both human checkpoints answered at the terminal (about $0.60, cap $1.00)
.\scripts\run-live.ps1 -Out .eval-artifacts/runs/capstone/MY-RUN.json -MaxCostUsd 1.00 `
  -Path planner,implementer,reviewer,tester,project_manager `
  -Task "Ticket CSV-EXPORT-1: add an export tasks to CSV feature. Plan it from what the team already recorded (file format, which tasks may be exported, the library, error codes, review standards), record the implementation decision with the correct classification, review it, test it against the recorded requirements, then set the ticket status."

# The locked holdout set, then scoring (about $2.70)
.\scripts\run-holdout-live.ps1
```

At each checkpoint the harness shows what you are approving and asks `Approve? [y/N]`, a role label (for example `engineering-lead`, never a personal name) and a note. Anything but `y` stops the run.

A run exits `0` when completed and `3` when stopped by a budget, a failed call, a failed gate or a human checkpoint; a stopped run always writes its transcript with the reason and `escalated_to_human: true`.

## Environment variables

| Variable | Default | Used for |
|---|---|---|
| `OPENROUTER_API_KEY` | none | Live runs only. Read at a hidden prompt by the scripts; never commit it. CI uses a repository secret, scoped to the one step that needs it. |
| `HUMAN_APPROVAL_MODE` | `off` | `interactive` (ask at the terminal), `file` (wait for `scripts/record_approval.py`), `off` (recorded as `skipped`, never as approved) |
| `MAX_RUN_COST_USD` | see `eval/run_controls.py` | Per-run estimated cost cap; checked before every model call |
| `MAX_RUN_TOKENS` | 300000 | Per-run token cap |
| `MAX_RUN_SECONDS` | 600 | Per-run agent time cap (time waiting on a human checkpoint is excluded) |
| `MAX_TOKENS_PER_CALL` | 4096 | Per-call output cap |
| `ORCHESTRATOR_MODEL` | `anthropic/claude-sonnet-4.6` | Model for every role (`-Model` in `run-live.ps1`) |
| `PRICE_INPUT_PER_MTOK`, `PRICE_OUTPUT_PER_MTOK` | 3.0, 15.0 | Prices for the cost estimate; set them when you change the model |
| `RETRIEVAL_BACKEND` | `sim` (library), `real` (CLI) | `real` uses the retrieval MCP server over `.memory/reference/` |
| `JUDGE_MODEL` | `anthropic/claude-sonnet-4.6` | Rubric judge |
| `AGENT_ROLE` | none | Set by `scripts/run-agent.*` and the harness; the MCP servers authorize by it |

## Repository map

| Path | What it holds |
|---|---|
| `eval/orchestrator.py` | The harness: roles, grant gate, entry-type scope, reviewer and tester gates with loop-back, format repair, human checkpoints, transcripts |
| `eval/run_controls.py` | Budgets, retries with backoff, fail-closed stop |
| `eval/human_approval.py`, `scripts/record_approval.py` | The two human checkpoints and their log |
| `mcp-servers/storage/`, `mcp-servers/retrieval/` | MCP servers with schema, role allow-lists, entry-type scope, classification ceilings, audit logs |
| `mcp/coursetools_server.py` | Course tool server with protected write paths |
| `.claude/agents/`, `agents/`, `skills/` | Versioned subagent definitions and skills |
| `eval/transcript_checks.py`, `eval/rubric_judge.py`, `eval/run_holdout.py`, `eval/rubric.json` | Evaluation: 14 deterministic checks, rubric judge, holdout scorer |
| `docs/holdout-task-set.md` | Locked holdout tasks |
| `.github/workflows/ci.yml` | CI: change classifier, policy gate, governed-file gate, evaluation harness, pipeline integrity, advisory review, audit trail |
| `scripts/run-agent.ps1`, `scripts/run-agent.sh` | Launch a role in its own container: read-only workspace and no memory mount unless its policy allows |
| `.eval-artifacts/runs/` | Committed run evidence (transcripts and audit logs) |
| `docs/` | Policy, ADRs, calibration log, holdout results, drill, PRD, capstone tracker |

## Governance in one paragraph

Least privilege is enforced in code at four layers: container mounts per role (`scripts/run-agent.*`); MCP server allow-lists by operation, entry type and classification ceiling; a grant gate in the harness that refuses any tool a role was not granted before a handler runs; and CI gates that block changes to prompts, skills, tool contracts and policy unless the policy and evaluation suites pass. Every refusal is audited. Two human checkpoints (plan approval and ticket update) are recorded with a role label and a note. Details: `docs/governance-policy.md`, ADR-007, ADR-009, `eval/red-team-results.md`.

## Course environment

The base container also carries the original LaunchCode course tooling (Slack and Gmail MCP servers, course skills and agents, DockerHub publishing). It is not needed for the capstone; its documentation moved to `docs/course-environment.md`.

## Capstone submission

| Item | Where |
|---|---|
| Architecture write-up | `docs/submission/01-architecture-writeup.pdf` (source `docs/architecture.md`) |
| Impact report and tool-evolution drill | `docs/submission/02-impact-report-and-drill.pdf` |
| One-pager | `docs/submission/03-one-pager.pdf` |
| Operations runbook | `docs/submission/04-runbook.pdf` |
| ADR package (ADR-001 to ADR-009) | `docs/submission/05-adr-package.pdf` |
| Rubric self-check | `docs/submission/06-rubric-self-check.pdf` |
| Sanitization note | `docs/submission/07-sanitization-note.pdf` |
| Slide deck | `docs/submission/08-slide-deck.pdf` |
| Video walkthrough | [link to be added] |

Rebuild the PDFs from their Markdown sources with `bash scripts/build_submission_pdfs.sh` (needs pandoc, xelatex and graphviz).
