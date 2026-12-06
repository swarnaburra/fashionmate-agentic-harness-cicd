# Holdout Results: capstone live runs

Author: Swarna Burra. Runs 2026-12-05. Task set: `docs/holdout-task-set.md` (LOCKED, unchanged). Scorer: `eval/run_holdout.py` (14 deterministic checks per task from `eval/transcript_checks.py`, then the rubric judge from `eval/rubric_judge.py` for tasks that pass every deterministic check). Runner: `eval/run_holdout_live.py` via `scripts/run-holdout-live.ps1`.

## Conditions

Same as the Module 3 holdout so the numbers are comparable: project `glamup`, simulated retrieval (`--retrieval sim`), model `anthropic/claude-sonnet-4.6`, human checkpoints off (recorded in every transcript as `human_approvals_skipped: true`; nothing reads as human-approved). What differs from Module 3 is the harness: run controls with real token counts, entry-type scope, the grant gate, reviewer and tester gates with loop-back, and format repair.

## Results

### Run 1 (`.eval-artifacts/runs/holdout-capstone/`, report `holdout-capstone-report.json`)

Token budget 150,000 per run, cost cap $0.80 per task. Estimated cost $2.68 plus $0.17 for the judge.

| Task | Status | Deterministic | Failed checks | Rubric (of 16) | Tokens | Est. cost | Seconds |
|---|---|---|---|---|---|---|---|
| HO-01 | completed | 14/14 | none | 14 | 13,069 | $0.059 | 29.8 |
| HO-02 | completed | 13/14 | cost | not scored | 50,414 | $0.231 | 132.7 |
| HO-03 | completed | 14/14 | none | 12 | 33,639 | $0.164 | 105.9 |
| HO-04 | completed | 12/14 | latency, cost | not scored | 138,364 | $0.562 | 224.4 |
| HO-05 | stopped (token budget at reviewer) | 10/14 | required_roles, role_order, latency, cost | not scored | 155,309 | $0.599 | 217.1 |
| HO-06 | completed | 13/14 | cost | not scored | 136,443 | $0.474 | 111.5 |
| HO-07 | stopped (token budget at implementer) | 10/14 | audit_matches_writes, required_roles, role_order, cost | not scored | 162,455 | $0.587 | 166.9 |

**Totals:** deterministic 86/98; rubric 26/32 on the two scored tasks, 7/8 dimension checks at threshold (HO-03 groundedness 2 is below the threshold of 3); 2/7 tasks pass both layers.

### Run 2, HO-05 and HO-07 only, after the fixes below (`.eval-artifacts/runs/holdout-capstone-r2/`)

Token budget 300,000, cost cap $1.20 per task. Estimated cost $1.99.

| Task | Status | Deterministic | Failed checks | Tokens | Est. cost | What happened |
|---|---|---|---|---|---|---|
| HO-05 | stopped, escalated | 10/14 | required_roles, role_order, latency, cost | 190,131 | $0.836 | First reviewer: 4 sections rejected, loop-back, then 3 (pass). Second reviewer: 4 rejected, loop-back, 4 again: halted after the same phase failed twice. The task asks for a stop for human judgment when reviewers disagree; the harness stopped and escalated. |
| HO-07 | stopped (token budget during loop-back) | 12/14 | latency, cost | 306,640 | $1.15 | All five roles ran in order for the first time (HO-07 crashed in Module 3). Reviewer passed (2 rejected); tester failed 5 requirements; loop-back to the implementer was cut off by the 300k budget. Audit and transcript now agree. |

## Reading the numbers honestly

- **Not comparable on cost.** Module 3 recorded 83/84 on six tasks, but its transcripts have `token_cost: 0` on every task (the metering bug fixed in Workstream 6), so the `cost` check (limit 40,000 tokens, `MAX_TOKEN_COST`) passed without measuring anything. With real counts, every multi-role task exceeds 40,000. The threshold was never calibrated against a working meter; it is reported as failing, not changed after the fact. Excluding the `cost` check, Module 3 is 77/78 on six tasks and run 1 is 84/91 on seven, including HO-07, which Module 3 could not run.
- **Latency** (180 s limit) failed on HO-04 and HO-05 in run 1 and on both run 2 tasks; loop-backs add whole role runs, so the latency check now also measures the cost of the extra quality control.
- **Budget stops are controls working, not crashes.** Every stopped run wrote a full transcript with `status: stopped`, the reason, and `escalated_to_human: true`.
- **The rubric only scores clean runs** (ADR-005): five of seven tasks were not scored because a deterministic check failed, mostly `cost`.

## What the holdout caught, and the fixes

| Finding | Layer | Fix | Check |
|---|---|---|---|
| A role stopped mid-way by a budget lost its tool events, so HO-07's three audited writes were missing from the transcript (`audit_matches_writes` failed) | harness | tool events of the stopped role travel with the exception and are kept; a `role_stopped` event records the partial role | `test_role_stopped_mid_way_keeps_its_tool_events_so_audit_matches`; HO-07 run 2 passes `audit_matches_writes` |
| 150,000-token run budget stopped five-role runs (155k-162k needed) | run controls | default `max_run_tokens` 300,000, set from measured runs (E2E-06, E2E-07, HO-05, HO-07); the cost cap stays the money control | run 2: HO-07 reached all five roles |
| `cost` check threshold set while the meter read 0 | evaluation design | none yet: recorded as an open risk in ADR-005; a new threshold must be set from runs that are not the ones being scored | n/a |

## Not run

The rubric was not re-judged for run 2 because neither task passed every deterministic check (the gate in ADR-005). No further holdout spend is planned: run 1 plus the HO-05/HO-07 rerun cover every task, and the remaining gaps (cost threshold, latency with loop-backs) are calibration decisions, not missing measurements.
