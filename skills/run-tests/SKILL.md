---
name: run-tests
description: Run the project test suite and report pass/fail per test. Backed by the coursetools test_runner tool.
version: 1.1.0
---

# run-tests

Runs the FashionMate test suite and reports pass or fail for each test. In this harness the
skill is executed through the coursetools `test_runner` tool (`mcp/coursetools_server.py`),
whose allow-list (`mcp/roles.allowlist.json`) must match the Activation Scope below.

## Activation Scope

- **Permitted roles:** implementer, tester
- **Denied roles:** orchestrator, planner, reviewer, project-manager, dependency-auditor
- **Reason:** Running tests is core to implementing and verifying a change. Read-only roles must not
  run it because a test run writes output and can change workspace state
  (`docs/governance-policy.md`, skill tables).

## Changelog

- **1.1.0 (2026-12-03):** version field added so changes to this skill are traceable; behaviour unchanged.
- **1.0.0 (Module 4, governance):** Activation Scope added and matched to the policy; enforced by
  `eval/test_policy.py::test_skill_scope_matches_policy` and by the coursetools allow-list.
- **Origin of the per-test requirement:** Iteration Log Run 1, Misfire 6 ("thin test evidence") showed
  `test_runner` returning only an aggregate PASS. Reporting pass or fail **per test** is the
  requirement this skill exists to keep.
