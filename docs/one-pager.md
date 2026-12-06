# One-pager: A Supervised AI Team for Small-Team Feature Tickets

Author: Swarna Burra. Date: 2026-12-05. Audience: engineering or product manager, no engineering background needed. Detail and sources: `docs/impact-report.md`.

## The problem

On a small product team (2 to 6 developers), the engineering lead writes the plan for each feature ticket, reviews every change, and updates the ticket by hand (`docs/capstone/00-scope-and-inventory.md`, section 1). That work is repetitive and depends on one person. Handing it to AI without controls is risky: in an early version of this system, the AI worked on the wrong task and still approved its own work (`docs/eval-first-run.md`: quality score 6 of 16).

## What the system does

A ticket goes in. Five AI "roles" handle it in order, like a small team: one plans, one makes the change, one reviews it, one tests it, and one updates the ticket. Each role can only use the tools its job needs. Fixed rules (not AI judgment) check each hand-off: if the tester finds a problem, the work goes back for one fix, and if it fails twice, the system stops and asks a person. A person must approve the plan before any work starts, and must approve before the ticket is changed.

## Results (test runs, 2026-12-05)

- **It finished a real ticket correctly.** On the reference ticket, the plan was approved, the reviewer raised no issues, all 29 test checks passed, and the ticket was closed only after the lead approved it (`.eval-artifacts/runs/capstone/E2E-07.json`).
- **Quality on unseen test tasks went up.** Average quality score on scored tasks rose from 7.6 to 13.0 out of 16 (`docs/calibration-log.md`; `docs/holdout-results.md`).
- **It refused to close unfinished work.** In one run the tester found 2 gaps the reviewer had missed, and the ticket was marked "Needs Work", not "Done" (`docs/calibration-log.md`).
- **Cost per finished ticket: about $0.59** in AI usage, estimated from usage counts. The earlier single-AI check averaged about $0.04 per run, but it did one simple job, not five (`docs/capstone/module-1-baseline/iteration-log.md`).

## Risks and how they are controlled

- **The AI does more than its job.** This happened once; it is now blocked by the system itself, not just by instructions, and later runs stayed in bounds.
- **Runaway cost.** Every run has a spending cap and stops itself when it hits it.
- **The AI closes a ticket on bad work.** Tests must all pass, and a person approves every ticket change.
- **Switching to a cheaper AI model quietly lowers quality.** We tested a model 28 times cheaper: it failed the checks and the system stopped it instead of closing the ticket (`docs/tool-evolution-drill.md`).
- **Leaked secrets or private data.** Keys are never stored in the project; test data is invented. See `docs/sanitization-note.md`.

## Cost of proving it, and limits

All test runs together cost about $7.49 in AI usage (`docs/impact-report.md`, section 8). One person ran and approved everything, the ticket and test tools are simulated, and the sample is small (one finished ticket, seven unseen test tasks).

## Recommendation and next steps

Run a supervised pilot on one real team for a few weeks, keeping both human approvals.
1. Connect the real ticket tracker and real test suite.
2. Measure how long the lead actually spends reviewing, compared with today.
3. Try a cheaper model for the planning and ticket roles only, through the same checks, before changing anything by default.
