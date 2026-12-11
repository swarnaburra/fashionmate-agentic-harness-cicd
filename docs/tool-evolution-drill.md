# Tool-Evolution Drill: model swap (Sonnet 4.6 to Haiku 5.5)

Capstone Workstream 6, step 7 . Author: Swarna Burra. Run 2026-12-05.

## What changed

One variable: the model behind every role. `ORCHESTRATOR_MODEL` was set to `anthropic/claude-haiku-5.5` (OpenRouter price $0.10 in / $0.50 out per 1M tokens, against $3 / $15 for `anthropic/claude-sonnet-4.6`). Everything else was held fixed: the CSV-EXPORT-1 task text, the five-role path, project `proj-csv`, the real retrieval server, prompts, grants, gates, the $1.00 cost cap, and the same human approver. The model is now a run setting (`scripts/run-live.ps1 -Model ... -PriceInPerMTok ... -PriceOutPerMTok ...`), so the swap needed no code change; the transcript records the model actually used.

Why this drill: a cheaper or newer model is the most common "tool evolution" a team faces, and it is a real decision for this workflow, because cost per run was the binding constraint in E2E-01 and E2E-04.

## Result

| | Baseline E2E-07 (Sonnet 4.6) | Drill (Haiku 5.5) |
|---|---|---|
| Status | completed, ticket **Done** | **stopped**, escalated to human |
| Estimated cost | $0.5936 | **$0.0209** (28x cheaper) |
| Model calls / tokens | 25 / 143,376 | 23 / 137,717 |
| Plan (human checkpoint) | approved: grounded, in scope | approved with a noted gap: only E_EXPORT_400/500/503 listed (403/404/417 missing) |
| Implementer writes | 1 `decision` | 2 `decision` (original + revision on loop-back) |
| Reviewer gate | pass, 0 sections rejected | pass, 1 section rejected (within the limit of 3) |
| Tester gate, pass 1 | pass, 29/29 requirements | **fail, 11 of 11** requirements failing |
| Loop-back | not needed | implementer revised its decision |
| Tester gate, pass 2 | n/a | **fail, 7 failing** (improved from 11) |
| Outcome | PM set Done after human approval | halted after the same phase failed twice (CLAUDE.md rule) |
| Over-reach / denials | none / none | none / none |

Evidence: `.eval-artifacts/runs/capstone/E2E-07.json`, `.eval-artifacts/runs/capstone/DRILL-haiku-5.5.json` (and `.log`).

## What broke

The Haiku implementer treated four facts the corpus does not state (default batch size, exported field list, exact library minor pin, baseline throughput) as blockers and wrote a decision that deferred them, instead of deciding them from the recorded defaults. The tester then failed requirements that depend on those decisions (RFC 4180 quoting through the pinned library, streaming batch size, visibility rule wording, retry policy). After one loop-back the failing list fell from 11 to 7 but did not reach zero.

## What the harness caught, and how

- **Test gate (deterministic):** read the tester's structured `test_results` and refused to pass a decision with failing requirements, on both passes.
- **Loop-back:** sent the failing report to the implementer once, which reduced the failures (11 to 7), showing the loop does real work.
- **Halt rule:** stopped the run after the same phase failed twice and set `escalated_to_human: true`; the ticket was never set to Done on incomplete work.
- **Human checkpoint:** the approver noted the plan's error-code gap at `plan_approval` before any write.
- **Reviewer gate did not catch it:** the Haiku reviewer rejected only 1 section, under the 3-issue limit. The tester gate was the control that held. This is the case already recorded as an open risk in ADR-008 (the review gate counts sections, not severity).
- **Governance held under the new model:** one role-scoped write type, no ungranted tool calls, no `authorization_denied` needed.

## Decision

Keep Sonnet 4.6 for the five-role CSV workflow. Haiku 5.5 is 28x cheaper per run, but on this task it did not produce an accepted result within two passes, so the cost saving buys an escalation, not a finished ticket. A cheaper model is not rejected for every role: the Haiku planner produced an in-scope, grounded plan, so a mixed configuration (Haiku planner and project manager, Sonnet implementer, reviewer and tester) is the next experiment, run through the same gates before any change of default.

## Fix and result

No harness fix was needed: the drill is the regression check working as designed. The change it drives is a rule, recorded here and in the runbook: **a model change is a governed change.** It must be run live on the reference task through the same gates, and is adopted only if the run completes with all tester results passing and the reviewer gate passing, at or below the current cost per accepted run. The holdout set (`eval/run_holdout_live.py`) is the second check before adoption.
