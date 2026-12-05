# ADR-005: Score runs with a deterministic gate first, then a four-dimension rubric judged by a direct API call

## Status
Accepted

## Context

The workflow needs a quality bar that a run can pass or fail, and that stays the same across calibration cycles so results can be compared. Two kinds of failure have been seen. Structural failures (a skipped reviewer, a leaked canary, a write without a classification, a forbidden operation) are visible in the transcript and the audit log and have one correct answer. Quality failures (working on the wrong task, citing documents that do not support the claim, an unusable plan) are not visible to a structural check. The first multi-agent run showed the gap directly: run `RUN-20261105-003755` passed 14/14 deterministic checks and scored 0/5 on the rubric (aggregate 6/16), because all four subagents worked on an unrelated "permit empty arrays" change and cited rate-limit documents that never mention it (`docs/eval-first-run.md`).

The origin of the rubric is Module 1 (`docs/capstone/module-1-baseline/rubric.md`): five dimensions for a single-agent build-verification workflow, scored 1 to 4, with a run passing only if every dimension is 3 or higher. That workflow was one agent running one command; its dimensions (execution fidelity, verdict accuracy, evidence quality, scope compliance, recommendation quality) are specific to it (`docs/capstone/module-1-baseline/README.md`; `docs/capstone/00-scope-and-inventory.md`, section 3).

Module 3 carried this into a multi-agent harness: 14 deterministic transcript checks and a rubric judge that ran `claude -p` inside `/workspace`. The 2026-11-07 Calibration Summary recorded a judge-bias risk: the CLI judge loaded the project's `CLAUDE.md` and described itself as the CSV-export orchestrator. At capstone step 5 the holdout runner in this repository was broken on import, because the checks and judge had never been carried over (`docs/calibration-log.md`, "2026-12-03: Holdout runner restored and HO-07 crash fixed").

## Decision

Score every run in two layers, in a fixed order: first the 14 deterministic checks in `eval/transcript_checks.py` against the transcript and audit log, and only if all 14 pass, the rubric in `eval/rubric.json` (four dimensions: correctness, task_adherence, groundedness, clarity; each scored 1 to 4 with level descriptions and examples; pass threshold 3 per dimension and 12 overall), judged one dimension per call by `eval/rubric_judge.py`, which calls the model API directly (not `claude -p`) under the run controls in `eval/run_controls.py`, and scored over the locked holdout set in `docs/holdout-task-set.md` by `eval/run_holdout.py`.

## Alternatives considered

- **Deterministic checks only.** Rejected. `RUN-20261105-003755` passed 14/14 deterministic checks while the rubric scored 0/5 (aggregate 6/16): the run pursued a different task and cited unrelated sources (`docs/eval-first-run.md`). The calibration log lists this as a near-miss pattern ("Structural checks alone cannot see grounding or task adherence"), and reflection-log entry 9 records the resulting rule that a run is never reported as passing on deterministic checks alone.
- **Rubric only, with structural problems left to the judge.** Rejected. Structural failures have exact answers in the transcript and audit log (role order, canary, grant list, forbidden operations); a model judge would score them with variance and cost. `eval/run_holdout.py` states the gate: a rubric score on a malformed run is not meaningful.
- **Keep the Module 3 `claude -p` judge.** Rejected. The 2026-11-07 Calibration Summary records that the CLI judge loaded `CLAUDE.md` and described itself as the CSV-export orchestrator, so project instructions could colour its scores. The direct API call in `eval/rubric_judge.py` sends only the rubric dimension and the transcript.
- **Reuse the Module 1 five-dimension rubric.** Rejected. It was written for one agent running `npm run build` (execution fidelity against one command, verdict against one exit code); those dimensions do not apply to a five-role ticket-to-implementation pipeline. `docs/capstone/00-scope-and-inventory.md`, section 3, keeps Module 1 as the origin baseline and states that comparing the two number for number would be misleading.
- **Average-based pass (aggregate threshold only).** Not chosen on its own. Each dimension also has a threshold of 3, following the Module 1 rule that one weak dimension fails the run even if the others are high. The aggregate threshold (12 of 16) is kept as a second line.
- **Two layers, deterministic gate first, direct API judge.** Preferred, for the reasons in Decision.

## Consequences

Structural failures are caught exactly and for free: `eval/run_holdout.py --deterministic-only` makes no model calls, and `eval/test_transcript_checks.py` (in the gating deterministic CI step) re-scores the committed holdout transcripts and must reproduce the recorded Module 3 result, 83/84 with latency failing on HO-05 and HO-07 missing. It does, so the carried-over checks behave as they did when the baseline was recorded. Rubric scores are only produced for runs that are structurally sound, so a low rubric score always means a quality problem, not a malformed run. The judge's model call is injected, so parsing and thresholds are unit-tested without credit.

Costs and limits: the judge costs one model call per dimension per task (four per task), bounded by the per-run cost budget shared across judge calls. Transcripts longer than 60,000 characters are truncated before judging (`MAX_TRANSCRIPT_CHARS` in `eval/rubric_judge.py`), so the end of a long run is not seen by the judge. The holdout set is locked: tasks are not edited after failures, so HO-07 assertion 2 (project manager makes one `write_entry`) is expected to fail by design, because governance denies that write (`docs/holdout-task-set.md`, Known gaps).

## Open risks

- **Few live rubric scores with the new judge.** The 2026-12-05 holdout run scored only two tasks with `eval/rubric_judge.py` (26/32, `docs/holdout-results.md`); the earlier results (first run 6/16; holdout 38/80) came from the Module 3 `claude -p` judge, so the two are not directly comparable. Revisit once more clean runs are judged.
- **The `cost` check threshold (40,000 tokens) was never calibrated.** It was set while `token_cost` was always 0, so it passed without measuring; with real counts it fails on every multi-role task and blocks those tasks from rubric scoring. It was deliberately not changed after seeing the holdout results. Revisit by setting it from runs that are not the ones being scored (for example the E2E runs: four roles about 50k-140k, five roles about 143k-160k).
- **The judge is a model scoring a model's work with no agreement check.** Scores have not been compared against a human scorer or across repeated judge calls on the same transcript. Revisit if two judge runs on the same transcript disagree by more than one level on any dimension.
- **Truncation at 60,000 characters.** Five-role runs with loop-backs are long (E2E-06 used 160,243 tokens); a truncated transcript can hide late failures such as the project manager's status. Revisit when any judged transcript is truncated.
- **Rubric layer is advisory in CI.** CI runs the deterministic harness as gating and the rubric harness as advisory (`.github/workflows/ci.yml`, "Run rubric harness (advisory)"), so a quality regression does not block a merge. Revisit if a merged change is later found to have lowered rubric scores on the holdout set.

## Evidence

- Rubric: `eval/rubric.json` (4 dimensions, thresholds 3 per dimension, 12 overall).
- Origin rubric and baseline: `docs/capstone/module-1-baseline/rubric.md`, `docs/capstone/module-1-baseline/README.md`; `docs/capstone/00-scope-and-inventory.md`, section 3.
- Judge: `eval/rubric_judge.py` (direct API call, run controls, injected judge).
- Deterministic checks: `eval/transcript_checks.py` (14 checks); `eval/test_transcript_checks.py` (re-scores committed holdout, 83/84).
- Runner and gate: `eval/run_holdout.py` ("a task that fails any deterministic check gets no rubric score").
- Locked holdout set: `docs/holdout-task-set.md` (7 tasks, Known gaps).
- First-run evidence for the two-layer rule: `docs/eval-first-run.md` (`RUN-20261105-003755`, 14/14 deterministic, 0/5 rubric); `docs/reflection-log.md`, entry 9.
- Judge-bias finding and holdout baseline: `docs/calibration-log.md`, "Calibration Summary: 2026-11-07" (83/84 deterministic, 38/80 rubric, Remaining gaps).
- Carry-over and judge change: `docs/calibration-log.md`, "2026-12-03: Holdout runner restored and HO-07 crash fixed (capstone step 5)".
- Reviewer-conflict check that the gate relies on: `docs/calibration-log.md`, "Conflicting reviewers" (fix a5e0643).
- Advisory model review false-positive rates, which inform keeping model judgement out of gating: `docs/calibration-log.md`, "Advisory review calibration".
