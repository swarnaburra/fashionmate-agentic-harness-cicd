# One-pager: A Supervised AI Team for Small-Team Feature Tickets

Author: Swarna Burra. For an engineering or product manager; no engineering background needed. Every figure is sourced in `docs/impact-report.md`.

## The problem

On a small product team (2 to 6 developers), the engineering lead writes the plan for each feature ticket, reviews every change, and updates the ticket by hand.

## What the system does

A ticket goes in. Five AI "roles" handle it in order, like a small team: one plans, one makes the change, one reviews it, one tests it, and one updates the ticket. Each role can only use the tools its job needs. Fixed rules (not AI judgment) check each hand-off: if the tester finds a problem, the work goes back for one fix, and if it fails twice, the system stops and asks a person. A person must approve the plan before any work starts, and must approve before the ticket is changed.

## Results (test runs, 2026-12-05)

- **It finished a real ticket correctly.** On the reference ticket, the plan was approved, the reviewer raised no issues, all 29 test checks passed, and the ticket was closed only after the lead approved it.
- **It refused to close unfinished work.** In one run the tester found 2 gaps the reviewer had missed, and the ticket was marked "Needs Work", not "Done".

## Risks and how they are controlled

- **The AI does more than its job.** This happened once; it is now blocked by the system itself, not just by instructions, and later runs stayed in bounds.
- **Runaway cost.** Every run has a spending cap and stops itself when it hits it.
- **The AI closes a ticket on bad work.** Tests must all pass, and a person approves every ticket change.
- **Switching to a cheaper AI model quietly lowers quality.** We tested a model 28 times cheaper per attempt: it never produced an acceptable result, and the system stopped it instead of closing the ticket.
- **Leaked secrets or private data.** Keys are never stored in the project; test data is invented.

## Cost of proving it, and limits

All test runs together cost about $7.49 in AI usage. One person ran and approved everything, the ticket and test tools are simulated, and the sample is small (one finished ticket, seven unseen test tasks).

## Recommendation and next steps

Run a supervised pilot on one real team for a few weeks, keeping both human approvals:

1. Connect the real ticket tracker and real test suite.
2. Measure how long the lead actually spends reviewing, compared with today.
3. Try a cheaper model for the planning and ticket roles only, through the same checks, before changing anything by default.
