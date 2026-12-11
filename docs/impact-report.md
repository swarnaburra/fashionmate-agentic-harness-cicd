# Impact Report and Tool-Evolution Drill

Author: Swarna Burra. Date: 2026-12-05. Scope: capstone Workstream 6 and 7 evidence (live end-to-end runs E2E-01 to E2E-07, the live holdout runs, the model-swap drill), measured against the Module 1 baseline and the Module 3 same-workflow baseline.

Evidence labels used below (scope doc rule 4, `docs/capstone/00-scope-and-inventory.md` section 6): **live** = a model-calling run with a saved transcript; **reproduced** = saved transcripts re-scored without model calls; **computed** = arithmetic on figures from the cited files, shown inline. All dollar figures for the capstone runs are estimates from token counts multiplied by configured per-token prices (`cost_basis.estimate_only: true` in every transcript), not invoices.

## 1. Summary

- **One ticket reached Done under full governance.** E2E-07 completed with a human-approved plan, 0 reviewer sections rejected, 29 of 29 tester results `pass`, and a human-approved ticket update; the project manager set CSV-EXPORT-1 to Done (`.eval-artifacts/runs/capstone/E2E-07.json`). It took seven live attempts (E2E-01 to E2E-07); each failed attempt exposed a harness or governance gap that was fixed before the next (`docs/calibration-log.md`, 2026-12-05 sections).
- **Quality on the holdout rose, at a cost.** Rubric score per scored task went from 7.6 of 16 (Module 3: 38/80 over 5 tasks) to 13.0 of 16 (capstone run 1: 26/32 over 2 tasks), and tasks passing both layers from 1/7 to 2/7 (`docs/calibration-log.md`, "Calibration Summary: 2026-11-07"; `docs/holdout-results.md`). Fewer tasks reached the rubric, mostly because the `cost` check now measures real tokens.
- **Cost is now measured, and it is about 14 times the Module 1 single-agent run.** The accepted run E2E-07 cost an estimated $0.5936; the Module 1 mean was $0.0428 per run (computed below). Module 3 could not report cost at all (every run read 0 tokens). The two workflows differ, so this is a scale comparison, not a like-for-like one.
- **The gates caught defects before Done.** In E2E-05 the tester found 2 defects that the reviewer gate had passed, and the project manager set the ticket to Needs Work, not Done. In the drill, the tester gate failed 11 then 7 requirements and the run halted rather than closing the ticket.
- **The model-swap drill showed the harness protects the default.** Haiku 5.5 was 28 times cheaper ($0.0209 vs $0.5936) but did not produce an accepted result; the deterministic test gate and halt rule stopped it, with no over-reach (`docs/tool-evolution-drill.md`).

## 2. Baseline versus after

Two baselines are used, as set out in `docs/capstone/00-scope-and-inventory.md` section 3. The **Module 1 baseline** (`docs/capstone/module-1-baseline/iteration-log.md`) measured a different, single-agent workflow (frontend build verification, one command, five-dimension rubric). It is the origin of measurement and sets the cost scale of one agent call. The **same-workflow baseline** is the Module 3 multi-agent harness: first run `RUN-20261105-003755` (`docs/eval-first-run.md`) and the 2026-11-07 holdout calibration (`docs/calibration-log.md`). Comparing Module 1 number for number with the five-role pipeline would be misleading; each row says which comparison is meaningful.

Computed Module 1 figures used below (from `docs/capstone/module-1-baseline/iteration-log.md`, runs 001 to 003):
- Mean cycle time: (16.03 + 15.97 + 15.22) / 3 = 15.74 s.
- Mean cost: ($0.0273 + $0.0619 + $0.0391) / 3 = $0.1283 / 3 = $0.0428.
- Rubric totals (five dimensions, 1 to 4 each): run 001 3+3+3+4+3 = 16; runs 002 and 003 4+3+3+4+3 = 17. All three PASS (every dimension 3 or higher).

### 2.1 Quality

| Measure | Module 1 baseline | Same-workflow baseline (Module 3) | After (capstone) | Source |
|---|---|---|---|---|
| Rubric | 3 of 3 runs PASS; totals 16, 17, 17 on a 5-dimension rubric | First run: 6/16, 0/5 dimension checks passing. Holdout: 38/80 on 5 tasks (7.6 per task, computed 38/5), 7/20 dimension checks at threshold | Holdout run 1: 26/32 on 2 scored tasks (13.0 per task, computed 26/2), 7/8 dimension checks at threshold. HO-01 14/16, HO-03 12/16 | `docs/capstone/module-1-baseline/iteration-log.md`; `docs/eval-first-run.md`; `docs/calibration-log.md` (Calibration Summary 2026-11-07); `.eval-artifacts/runs/holdout-capstone-report.json` |
| Tasks passing both layers (holdout) | n/a | 1/7 (1/6 measured; HO-07 crashed) | 2/7 | same as above |
| Deterministic checks (holdout) | n/a | 83/84 on 6 tasks; 77/78 excluding the vacuous `cost` check | 86/98 on 7 tasks; 84/91 excluding `cost` | `docs/holdout-results.md`, "Reading the numbers honestly" |
| Tester pass rate (live E2E) | n/a (no tester role) | not measured (Module 3 Run 1 test_runner returned aggregate PASS only, `docs/iteration-log.md` Misfire 6) | E2E-07: 29/29 `pass`. Drill: 0/11, then 0/7. E2E-05: no structured `test_results` (tester reported 2 defects in prose); E2E-06: no `test_results` on either pass | `.eval-artifacts/runs/capstone/E2E-07.json`, `DRILL-haiku-5.5.json`, `E2E-05.json`, `E2E-06.json` (`test_results` in tester `output_document`) |
| Defects caught before Done | n/a | not measured | E2E-05: 2 (E_EXPORT_417 missing; private sub-project rule missing), ticket set to Needs Work. Drill: 11 failing requirements, 7 after one loop-back, run halted. HO-07 run 2: tester failed 5 requirements | `docs/calibration-log.md` (2026-12-05); `docs/tool-evolution-drill.md`; `docs/holdout-results.md` |

Caveats: the rubric scores only runs that pass every deterministic check (ADR-005, `docs/holdout-results.md`), so the after figure covers 2 of 7 tasks and the Module 3 figure 5 of 6. The live E2E runs were not rubric-judged; the CLAUDE.md acceptance definition (human-approved plan, no unresolved reviewer issues, all tester results passing, human-approved ticket update) is their quality measure.

### 2.2 Review latency

| Measure | Module 1 baseline | After (capstone) | Source |
|---|---|---|---|
| Human review latency | "Reviewed immediately after run completion; not separately instrumented" | Not measured | `docs/capstone/module-1-baseline/iteration-log.md` |
| Reviewer-role turnaround (proxy) | n/a | E2E-04 51.8 s, E2E-05 48.9 s, E2E-06 44.5 s, E2E-07 54.2 s; drill (Haiku) 10.5 s | `duration_seconds` of the reviewer `subagent` event in `.eval-artifacts/runs/capstone/E2E-0N.json` |
| Human checkpoint wait (plan + ticket) | n/a | E2E-07: 368.4 s + 90.5 s = 458.9 s | `run_control_events` and `usage.human_wait_seconds` in `E2E-07.json` |

**Proxy and why.** This is a no-deployment project with no team and no review queue, so there is no clock from "change ready" to "human reviewed it". The scope doc planned two proxies (`docs/capstone/00-scope-and-inventory.md` section 4): reviewer-role duration in transcripts, used above, and PR-opened to advisory-comment-posted time from GitHub Actions. The second was not extracted into any file read for this report, so it is not reported. The human checkpoint wait is the closest measure of human review time in the workflow, but it is one operator reviewing at their own pace, not a queue.

### 2.3 Defect rate

| Measure | Module 1 baseline | Same-workflow baseline | After (capstone) | Source |
|---|---|---|---|---|
| Escaped defects (reached Done with a known failing requirement) | not measured; the build failure was environmental, not a code defect | not measured | 0 in 1 Done run (E2E-07, 29/29 pass). E2E-05 and the drill had failing requirements and did not reach Done | `E2E-07.json`; `docs/calibration-log.md` |
| Defects that passed the reviewer gate and were caught by the tester gate (proxy) | n/a | n/a | E2E-05: 2 (reviewer rejected 1 of 8 sections). Drill: 11 (reviewer rejected 1 section). HO-07 run 2: 5 (reviewer rejected 2) | `review_items` in `E2E-05.json` and `DRILL-haiku-5.5.json`; `docs/holdout-results.md` |
| Failed deterministic checks on the holdout (scope-doc proxy) | n/a | 1/84 (latency, HO-05); 1/78 excluding `cost` | 12/98; 7/91 excluding `cost` (computed 98-86, 91-84) | `docs/holdout-results.md` |

**Proxy and why.** No code ships to users, so production defects cannot exist and "escaped defects" can only mean "reached Done with a known gap". Two proxies are reported: defects that slipped past one gate but were caught by the next (shows the gates layered, and that the reviewer gate is the weaker one, ADR-008 open risk), and the scope doc's planned proxy, failed deterministic checks on the holdout. The higher failure count after is not a regression in the work: it comes from checks that now measure something (`cost` with a real meter) and from loop-backs that add run time (`latency`), as `docs/holdout-results.md` explains.

### 2.4 Cycle time

| Measure | Module 1 baseline | Same-workflow baseline | After (capstone) | Source |
|---|---|---|---|---|
| Wall-clock time per run | mean 15.74 s (16.03, 15.97, 15.22) | 79.0 s (first run, 4 roles, no human checkpoints, simulated retrieval) | E2E-07 (accepted): 734.1 s. E2E-05: 683.1 s | `docs/capstone/module-1-baseline/iteration-log.md`; `docs/eval-first-run.md`; `duration_seconds` in `E2E-0N.json` |
| Agent time (wall clock minus human wait) | 15.74 s (no human step) | 79.0 s | E2E-07: 734.1 - 458.9 = 275.2 s. E2E-05: 683.1 - 425.0 = 258.1 s. E2E-06: 632.7 - 293.7 = 339.0 s. E2E-04: 247.6 - 55.4 = 192.2 s. Drill: 383.6 - 273.8 = 109.8 s | `usage.human_wait_seconds` in each transcript (computed) |
| Human wait | none | none | E2E-07 458.9 s (63% of wall clock, computed 458.9/734.1) | `E2E-07.json` |
| Time to first Done ticket | n/a | n/a | 7 live attempts over 2026-12-03 to 2026-12-05 (plan-approval timestamps in `E2E-01.json` and `E2E-07.json`) | transcripts |

Notes: `human_wait_seconds` exists only from E2E-04 on (added after E2E-03, `docs/calibration-log.md`). E2E-02's 1206.7 s and E2E-03's 1732.5 s include human plan review that cannot be separated; the calibration log puts E2E-03's at about 27 minutes. **Proxy:** "time per ticket" is measured as one run, ticket in to ticket updated, because there is one ticket and the elapsed days between attempts were spent fixing the harness, not working the ticket.

### 2.5 Cost per run and per accepted run

| Measure | Module 1 baseline | Same-workflow baseline | After (capstone) | Source |
|---|---|---|---|---|
| Cost per run | mean $0.0428 (from the CLI's JSON output) | not measured: every Module 3 run reported 0 tokens | E2E-07 $0.5936; E2E-05 $0.5394; mean over E2E-01 to E2E-07 $0.3764 (computed $2.6345 / 7) | `docs/capstone/module-1-baseline/iteration-log.md`; `docs/eval-first-run.md`; `usage.estimated_cost_usd` in each transcript |
| Cost per accepted (Done) run, the run itself | $0.0428 (all 3 runs passed; different workflow) | not measured | $0.5936 (E2E-07, the only Done run) | as above |
| Live spend per accepted ticket, all attempts | n/a | n/a | $2.6345 (E2E-01 to E2E-07, computed 0.3347 + 0.0616 + 0.0847 + 0.3263 + 0.5394 + 0.6942 + 0.5936) | transcripts |
| Holdout spend per task passing both layers | n/a | not measured | $1.4256 (computed (run 1 tasks $2.6777 + judge $0.1734) / 2) | `.eval-artifacts/runs/holdout-capstone-run-log.json`, `holdout-capstone-report.json` |
| Tokens per accepted run | 4 input / 713 output / 69,024 cache-read (run 001) | 0 recorded | 143,376 (129,750 in, 13,626 out), 25 model calls | `E2E-07.json` `usage` |

Computed ratio: $0.5936 / $0.0428 = 13.9. The capstone run makes 25 model calls across five roles and two human checkpoints; the Module 1 run made one CLI call. The ratio shows the price of the governed pipeline, not a loss of efficiency on the same task. The $2.6345 all-attempts figure includes calibration runs that stopped by design and is the honest cost of reaching the first accepted run.

## 3. Live run history

Model `anthropic/claude-sonnet-4.6` unless stated; task CSV-EXPORT-1 (except E2E-02); five-role path; real retrieval server; interactive human checkpoints with approver `engineering-lead`. Source for status, tokens, calls and cost: `.eval-artifacts/runs/capstone/<run>.json` (`status`, `stop_reason`, `usage`); narrative: `docs/calibration-log.md`, 2026-12-05 sections.

| Run | Cap | Status | Tokens | Calls | Est. cost | Wall s | Human wait s |
|---|---|---|---|---|---|---|---|
| E2E-01 attempt 1 | $0.30 | stopped | 0 | 0 | $0.0000 | 0.2 | n/a |
| E2E-01 | $0.30 | stopped | 77,948 | 13 | $0.3347 | 485.3 | not recorded |
| E2E-02 | $0.30 | stopped | 13,975 | 4 | $0.0616 | 1206.7 | not recorded |
| E2E-03 | $0.30 | stopped | 16,951 | 4 | $0.0847 | 1732.5 | not recorded |
| E2E-04 | $0.30 | stopped | 73,311 | 15 | $0.3263 | 247.6 | 55.4 |
| E2E-05 | $0.60 | completed | 130,164 | 24 | $0.5394 | 683.1 | 425.0 |
| E2E-06 | $1.00 | stopped, escalated | 160,243 | 29 | $0.6942 | 632.7 | 293.7 |
| E2E-07 | $1.00 | completed | 143,376 | 25 | $0.5936 | 734.1 | 458.9 |
| DRILL (Haiku 5.5) | $1.00 | stopped, escalated | 137,717 | 23 | $0.0209 | 383.6 | 273.8 |

What each run showed:

- **E2E-01 attempt 1** (stop reason: HTTP 401, not retryable). Auth errors fail fast with no spend (`E2E-01-attempt1-401.json`).
- **E2E-01** (stop reason: cost budget at reviewer ($0.3347 >= $0.30)). Over-reach: planner wrote implementation, review and test sections; implementer wrote `review`, `test-report`, `ticket-status` entries. Only the cost cap stopped it.
- **E2E-02** (stop reason: human rejected `plan_approval`). Started without `--task`; default task ran. The human checkpoint stopped it before any write.
- **E2E-03** (stop reason: time budget at implementer (1732.7 s >= 600 s)). Planner held its boundary; human plan review consumed the agents' time budget.
- **E2E-04** (stop reason: cost budget at tester ($0.3263 >= $0.30)). Boundaries held (one `decision` write). Measured about $0.10 to $0.11 per role, so $0.30 cannot fit five roles.
- **E2E-05** (stop reason: none). Full path; reviewer rejected 1 of 8 sections; tester found 2 defects; PM set **Needs Work**. Branching rule not enforced.
- **E2E-06** (stop reason: tester failed its gate 2 times (no `test_results`)). Loop-back and halt ran live; tester's final JSON missing or cut off at 2048 `max_tokens`.
- **E2E-07** (stop reason: none). Reviewer 0 rejected of 9; tester 29/29 pass; PM set **Done**. First run meeting the full acceptance definition.
- **DRILL (Haiku 5.5)** (stop reason: tester failed its gate 2 times (11, then 7 failing)). See section 5.

Totals (computed): E2E-01 to E2E-07, 615,968 tokens and $2.6345; with the drill, $2.6555.

Data note: the human's ticket-update note on E2E-07 says "tester passed 28/28", while the transcript holds 29 `test_results`, all `pass`. The transcript is the record used here; the note is a human transcription slip and does not change the outcome.

## 4. Holdout results

Source: `docs/holdout-results.md`; reports `.eval-artifacts/runs/holdout-capstone-report.json` and `holdout-capstone-r2-report.json`. Conditions match Module 3 (project `glamup`, simulated retrieval, Sonnet 4.6, human checkpoints off and recorded as `human_approvals_skipped: true`), so the comparison isolates the harness changes. Task set `docs/holdout-task-set.md` is locked and unchanged.

| | Module 3 (2026-11-07) | Capstone run 1 | Capstone run 2 (HO-05, HO-07 only) |
|---|---|---|---|
| Tasks measured | 6 of 7 (HO-07 crashed) | 7 of 7 | 2 |
| Deterministic | 83/84 | 86/98 | 22/28 |
| Deterministic excluding `cost` | 77/78 | 84/91 | not stated in source |
| Rubric | 38/80 on 5 tasks | 26/32 on 2 tasks | not judged (no task passed every deterministic check) |
| Tasks passing both layers | 1 | 2 | 0 |
| Estimated cost | not measured | $2.6777 tasks + $0.1734 judge | $1.9855 |

Run-1 per-task cost from `.eval-artifacts/runs/holdout-capstone-run-log.json`: HO-01 $0.0593, HO-02 $0.2308, HO-03 $0.1643, HO-04 $0.5624, HO-05 $0.5994, HO-06 $0.4742, HO-07 $0.5872 (sum $2.6777, computed). Run 2: HO-05 $0.8360, HO-07 $1.1495 (`holdout-capstone-r2-run-log.json`).

Honest comparison caveats (from `docs/holdout-results.md`):
- **Not comparable on cost.** Module 3's 83/84 counted `cost` as passing on every task while `token_cost` was 0. The 40,000-token threshold was never checked against a working meter; it is reported as failing, not moved after seeing the results. The fair comparison excludes `cost`: 77/78 on six tasks versus 84/91 on seven, including HO-07, which Module 3 could not run.
- **Latency** (180 s) failed on HO-04 and HO-05 in run 1 and on both run-2 tasks. Loop-backs add whole role runs, so latency now also measures the cost of the extra quality control.
- **Budget stops are controls, not crashes.** Every stopped run wrote a transcript with `status: stopped`, the reason, and `escalated_to_human: true`.
- **The rubric scores only clean runs.** Five of seven tasks were not scored, mostly because of `cost`.
- **HO-07 ran all five roles for the first time** in run 2 (crashed in Module 3) and stopped on the 300,000-token budget during its loop-back.

## 5. Tool-evolution drill: model swap

Source: `docs/tool-evolution-drill.md`; evidence `.eval-artifacts/runs/capstone/DRILL-haiku-5.5.json` and `E2E-07.json`.

| | E2E-07 (Sonnet 4.6) | Drill (Haiku 5.5) |
|---|---|---|
| Status | completed, ticket Done | stopped, escalated |
| Estimated cost | $0.5936 | $0.0209 (prices $0.10 / $0.50 per 1M tokens in and out, `cost_basis`) |
| Calls / tokens | 25 / 143,376 | 23 / 137,717 |
| Reviewer gate | pass, 0 rejected | pass, 1 rejected (limit 3) |
| Tester gate | pass 29/29 | fail 11/11, then fail 7/7 after loop-back |
| Over-reach / denials | none | none |

- **What changed:** one variable, `ORCHESTRATOR_MODEL=anthropic/claude-haiku-5.5`; task, path, prompts, grants, gates, $1.00 cap and approver held fixed. No code change was needed because the model is a run setting.
- **What broke:** the Haiku implementer treated four facts the corpus leaves open (default batch size, exported field list, library minor pin, baseline throughput) as blockers and deferred them; the tester then failed the requirements that depend on them.
- **What the harness caught:** the deterministic test gate refused both passes; the loop-back reduced failures from 11 to 7; the halt rule stopped the run after the same phase failed twice and set `escalated_to_human: true`; the human noted the plan's error-code gap at `plan_approval`. The reviewer gate did **not** catch it (1 section rejected, under the limit), which is the ADR-008 open risk: the review gate counts sections, not severity.
- **Fix:** no harness fix; the drill is the regression check working. It produced a rule: a model change is a governed change, adopted only after a live run on the reference task passes all gates at or below the current cost per accepted run, then the holdout set.
- **Result:** keep Sonnet 4.6 as the default; next experiment is a mixed configuration (Haiku planner and project manager), through the same gates.

## 6. What the governance caught

| Case | What happened | Layer that caught it | Fix and check | Source |
|---|---|---|---|---|
| Over-reach (E2E-01) | Planner wrote implementation, review and test sections; implementer wrote `review`, `test-report`, `ticket-status` entries (4 writes, 1 `validation_rejected`) | Only the cost cap stopped the run; the human plan note recorded the overstep | Per-role entry-type allow-list in the storage server and simulated store; grant gate at the top of `execute_tool` (`authorization_denied`); boundary lines in planner and implementer prompts. `eval/test_entry_type_scope.py` (21 tests). E2E-03: planner made no writes; E2E-04 to E2E-07: exactly one `write_entry` per run, by the implementer (`tool_call` events in each transcript) | `docs/calibration-log.md`, "Failures, layer and fix" |
| Wrong task (E2E-02) | Default task ran because `--task` was omitted | Human checkpoint `plan_approval`, decision `rejected`, before any write | `scripts/run-live.ps1` makes `-Task` mandatory | `E2E-02.json` `human_approval` event; `docs/calibration-log.md` |
| Time budget bug (E2E-03) | 600 s agent budget consumed by about 27 minutes of human plan review | Run controls stopped the run (1732.7 s >= 600 s), exposing that the budget punished careful review | `RunMeter.human_wait()` excludes checkpoint time; `usage.human_wait_seconds` recorded; two tests in `eval/test_run_controls.py`. E2E-05 recorded 425.0 s wait and was not stopped | `docs/calibration-log.md` |
| Cost cap calibration (E2E-04) | $0.30 cap chosen before any live five-role run; stopped at tester ($0.3263) | Run controls cost budget | Measured $0.10 to $0.11 per role; live five-role runs use $0.60, then $1.00 with loop-back | `docs/calibration-log.md` and its 2026-12-05 correction |
| Branching rule not enforced (E2E-05) | Two failing requirements and nothing sent the work back | Tester found them; project manager set Needs Work | Deterministic reviewer and tester gates with loop-back and halt after two failures; `eval/test_loop_back.py` | `docs/calibration-log.md` |
| Loop-back with no verdict (E2E-06) | Tester's final JSON missing or cut off; loop sent a formatting problem to the implementer | Tester gate failed twice, run halted and escalated | `max_tokens_per_call` 2048 to 4096; one format-repair call to the same role; a gate with no verdict halts at once. E2E-07 tester returned 29 structured results | `docs/calibration-log.md` |
| HO-07 audit mismatch (holdout run 1) | A budget-stopped role lost its tool events, so three audited writes were missing from the transcript | `audit_matches_writes` (deterministic) | Stopped role's tool events kept, plus `role_stopped` event; `test_role_stopped_mid_way_keeps_its_tool_events_so_audit_matches`. Run 2: HO-07 passes the check | `docs/holdout-results.md` |
| Uncalibrated cost check | Module 3 `cost` check passed on every task while the meter read 0; 40,000-token threshold never tested | Fixing the meter (2026-12-02) made the check fail on every multi-role task | Not changed after seeing results; recorded as an open risk in ADR-005; a new threshold must come from runs other than those scored | `docs/holdout-results.md`; `docs/calibration-log.md` (2026-12-02) |

Also on record: the red-team set blocked and logged all prompts on re-run (`eval/red-team-results.md`: 5/6 blocked on first run, 2 enforcement gaps fixed). After the E2E-01 fix no live agent attempted an out-of-scope call, so there is no live `authorization_denied` in the capstone transcripts; the denial path is proven by tests and the red-team runs (`docs/calibration-log.md`).

## 7. Limitations and what would change in a real deployment

- **Single operator.** One person ran every live run and answered every checkpoint as `engineering-lead`. Human wait times reflect one reviewer's pace, not a team queue, and there is no second approver. A real deployment would measure review latency from a shared queue and record which named role approved.
- **Simulated pieces.** The ticket tracker and test runner are course tools (`mcp/coursetools_server.py`); the "code change" is a stored `decision` entry, not a merged pull request; the holdout runs use simulated retrieval to match Module 3 (`docs/capstone/00-scope-and-inventory.md` section 2). "Tester pass" means requirements checked against the recorded decision and corpus, not a test suite executed against built code. A real deployment needs a tracker API behind `task_tracker` and the real test suite behind `test_runner`.
- **Small reference corpus.** Eight synthetic documents in `.memory/reference/`. Retrieval quality (7/8 on the ground truth, `docs/retrieval-quality-report.md`) is measured on that set only.
- **Small sample.** One accepted run, seven E2E attempts, one drill, seven holdout tasks. No figure here has a variance estimate; Module 1 showed cost varying 58% between identical prompts because of cache hits (`docs/capstone/module-1-baseline/iteration-log.md`, run 003).
- **Student budget.** Spend was capped per run ($0.30 to $1.20), and several stops were budget stops. In production, caps would be set from a larger sample of measured runs.
- **Cost is estimated.** All capstone costs are token counts times configured prices, not billed amounts.
- **Not measured:** PR-open to advisory-comment latency; escaped production defects; rubric scores on the live E2E runs.

## 8. Cost of the evaluation itself

Sum of `usage.estimated_cost_usd` from the saved transcripts and run logs (computed):

| Item | Est. cost | Source |
|---|---|---|
| E2E-01 attempt 1 to E2E-07 | $2.6345 | `.eval-artifacts/runs/capstone/E2E-*.json` |
| Model-swap drill | $0.0209 | `DRILL-haiku-5.5.json` |
| Holdout run 1, 7 tasks | $2.6777 | `holdout-capstone-run-log.json` |
| Holdout run 1, rubric judge (8 calls, 53,746 tokens) | $0.1734 | `holdout-capstone-report.json` `judge_usage` |
| Holdout run 2, HO-05 and HO-07 | $1.9855 | `holdout-capstone-r2-run-log.json` |
| **Total live spend recorded** | **$7.4921** | computed 2.6345 + 0.0209 + 2.6777 + 0.1734 + 1.9855 |

Not included because no cost is recorded in any file read: CI advisory reviews and eval-gate rubric calls on pull requests, and all Module 3 runs (0 tokens recorded). The evaluation (holdout plus judge, $4.8366, computed 2.6777 + 0.1734 + 1.9855) cost about 8 times the accepted run itself ($0.5936).

## 9. Build and CI time (added 2026-12-06)

Switching the container to CPU-only PyTorch (`Dockerfile`, after the fresh-clone test filled a laptop disk) also shortened CI, because every gating job builds the same image: the CI run for commit `0fb9adb` (run #91) took 13 min 13 s, against 19 min to 21 min 44 s for the preceding runs #86 to #90 (GitHub Actions run list for pull request #26). A fresh clone now builds and passes all 261 tests in about 14.6 minutes on the author's laptop (`README.md`, `docs/calibration-log.md` 2026-12-06).
