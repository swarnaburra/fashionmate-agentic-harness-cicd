---
name: draft-pr-description
description: Draft the pull-request description from the assembled run summary (what was built, review outcome, test outcome).
version: 1.1.0
---

# draft-pr-description

Turns `docs/run-summary.md` into a pull-request description: the change, the review outcome,
the test outcome, and any open risks. The draft is shown to a human before it is posted.

## Activation Scope

- **Permitted roles:** project-manager
- **Denied roles:** orchestrator, planner, implementer, reviewer, tester, dependency-auditor
- **Reason:** The project manager owns outward-facing status and PR text
  (`docs/governance-policy.md`, skill tables).

## Changelog

- **1.1.0 (2026-12-03):** version field added so changes to this skill are traceable; behaviour unchanged.
- **1.0.0 (Module 4, governance):** Activation Scope added and matched to the policy; enforced by
  `eval/test_policy.py::test_skill_scope_matches_policy`. The draft is shown to a human before it
  is posted, matching the human checkpoint before outward-facing actions in `docs/governance-policy.md`.
