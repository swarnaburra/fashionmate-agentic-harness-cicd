# ADR-002: Convert path-based routing step from agent to deterministic code

## Status

Proposed

## Context

The workflow contains a routing step that assigns work to a role based on changed file paths. The decision is structural: files under `tests/` go to the tester, files under `docs/` go to documentation/project-management work, and source changes go to the implementer. The main edge case is an unmatched path.

## Decision

Replace the agentic routing step with `scripts/route_task_deterministic.py`, which applies explicit ordered path rules and defaults unmatched paths to `implementer`.

## Alternatives considered

- Keep the agentic router. Rejected for the sample because the behavior is a lookup table, not judgment.
- Convert to deterministic code. Preferred, pending integration and full measurement.
- Keep both router and agent as fallback. Rejected because that preserves cost and governance complexity for a structural operation.

## Related decisions

Builds on ADR-001. Two lessons from that conversion shaped this one: identify the input class an agent handled by judgment that a script might miss, and write a test for it; mark model-only rubric dimensions as not applicable rather than failures.

## Open risks

- **Any `.md` path routes to project management.** `route_for_path` in `scripts/route_task_deterministic.py` sends every file ending in `.md` to `project-manager`, including agent definitions under `.claude/agents/` and `CLAUDE.md`, which are prompt changes governed by CI. Revisit before the router is used for governed changes: prompt files need an explicit rule ahead of the `.md` rule.
- **Unmatched paths default silently to the implementer.** New top-level folders (for example `mcp-servers/` or `schemas/`) match no rule and go to `implementer` with no warning. Revisit when a new top-level folder is added, or log every default route.
- **Not integrated or measured.** `eval/orchestrator.py` does not call the router; role order comes from the `--path` argument, and the script is exercised only by `eval/test_deterministic_router.py`. The status stays Proposed until integration and measurement exist.

## Evidence

Pending measurement and integration.
