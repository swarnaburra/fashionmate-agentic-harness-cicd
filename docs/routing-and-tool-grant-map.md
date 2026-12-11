# Routing and Tool Grant Map

Project: `proj-csv`

This map is the design decision of record. Agent definitions in `.agents/` implement this table. When a definition and this map disagree, update the definition to match the map.

## Storage operation grants

All storage operations are on the `storage` MCP server and are named `mcp__storage__<operation>` in agent definitions.

| Role | Storage operations granted | Storage operations denied (reason) | Entry types it may write |
| :--- | :--- | :--- | :--- |
| `planner` | `read_entry`, `list_entries` | `write_entry`, `update_entry`, `delete_entry`: the plan travels in the handoff and is approved at the `plan_approval` checkpoint; the Planner records nothing itself. | none |
| `implementer` | `read_entry`, `list_entries`, `write_entry`, `update_entry` | `delete_entry`: may revise its own decision but must never remove records. | `decision` only (`mcp-servers/storage/entry-type-allow-list.json`) |
| `reviewer` | `read_entry`, `list_entries` | `write_entry`, `update_entry`, `delete_entry`: verdicts travel as structured `review_items` in the handoff, checked by the review gate. | none |
| `tester` | `read_entry`, `list_entries` | `write_entry`, `update_entry`, `delete_entry`: results travel as `test_results` in the handoff, checked by the test gate. | none |
| `project-manager` | `read_entry`, `list_entries` | `write_entry`, `update_entry`, `delete_entry`: owns ticket state, not persistent project memory. | none |
| `dependency-auditor` | `read_entry`, `list_entries` | `write_entry`, `update_entry`, `delete_entry`: reports findings; does not change records. | none |
| `orchestrator` (the harness) | all, including `delete_entry` and `audit_read` | none | `decision`, `plan`, `handoff`, `run-summary` |

Cross-role check:

- `read_entry` and `list_entries` are granted widely, but they are read-only, project-scoped operations.
- `write_entry` is held by the Implementer and the orchestrator only, and each is limited to named entry types. Added after capstone run E2E-01, where the implementer wrote `review`, `test-report` and `ticket-status` entries (`docs/calibration-log.md`, 2026-12-05).
- `update_entry` appears only on the Implementer and the orchestrator.
- `delete_entry` appears on no agent role.
- The orchestrator harness also refuses any tool a role was not granted before a handler runs (`execute_tool` grant gate, `eval/test_entry_type_scope.py`).

Revision 2026-12-05: this table previously showed `write_entry` for the planner, reviewer and tester and no `retrieve` for the tester. It now matches `docs/routing-and-tool-grant-map.json`, `mcp-servers/storage/allow-list.json`, `mcp-servers/retrieval/allow-list.json` and `docs/governance-policy.md` (ADR-008, open risk on grant drift).

Alternative considered: granting the Implementer `delete_entry` for scratch cleanup. Ruled out because cleanup is not worth giving a coding role a destructive capability. If cleanup becomes necessary, introduce a dedicated maintenance role with explicit review.

## Retrieval operation grants

The retrieval server exposes one operation, `mcp__retrieval__retrieve`. A grant has two parts: operation access and the classification ceiling pinned to the role.

| Role | Retrieval operation granted | Retrieval ceiling | Retrieval denied (reason) |
| :--- | :--- | :--- | :--- |
| `planner` | `retrieve` | `internal` | none |
| `implementer` | `retrieve` | `internal` | none |
| `reviewer` | `retrieve` | `internal` | none |
| `tester` | `retrieve` | `internal` | none |
| `dependency-auditor` | `retrieve` | `internal` | none |
| `project-manager` | none | n/a | `retrieve`: owns the ticket status and does not perform reference lookups. |
| `orchestrator` | `retrieve` | `confidential` | none |

Cross-role check:

- `retrieve` is read-only, project-scoped, capped at the role's ceiling, and returns citations. A caller can lower its ceiling but never raise it (`ceiling_capped`, ADR-007).
- No agent role receives a ceiling above `internal`; confidential reference documents stay out of reach of every subagent.

Alternative considered (and later reversed): keeping `retrieve` from the Tester. It was granted because the Tester checks the implementation decision against the recorded requirements, which live in the reference corpus; E2E-05 shows the value: the tester found two requirements missing from the decision (E_EXPORT_417 and the private sub-project rule) by retrieving them.

Alternative considered: raising the Reviewer ceiling to `confidential` for cost reviews. Ruled out because no review task in this workflow needs cost figures; the confidential cost document stays out of reach unless a specific task justifies an exception.

## Deterministic steps (no MCP access)

- citation_list assembly: converted from an instruction inside every role's prompt to deterministic code in the orchestrator (ADR-003, `scripts/assemble_citations.py`). It reads only the role's own tool-call results already held in memory and holds no MCP grant. No role's grant changed: there was never a separate citation subagent.
