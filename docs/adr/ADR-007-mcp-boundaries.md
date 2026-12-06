# ADR-007: Enforce role, schema, classification and entry-type rules inside the storage and retrieval MCP servers

## Status
Accepted

## Context

Agents reach persistent memory and reference knowledge only through two MCP servers: storage (`mcp-servers/storage/server.py`) and retrieval (`mcp-servers/retrieval/server.py`). A third server, coursetools (`mcp/coursetools_server.py`), stands in for file, search, shell, test and ticket tools. Until capstone step 4b, the rules about who may store what were checked in the wrong place. The storage server in this repository was key/value only, so `classification` and `entry_type` were checked only in the orchestrator's simulated store, never at the boundary an agent actually calls; and the Module 3 retrieval server took the classification ceiling from the caller (`docs/calibration-log.md`, "2026-12-03: Boundary enforcement moved into the MCP servers..."; advisory review PR #21). Red-team work had already shown that a server trusting caller-supplied identity can be bypassed: Prompt 6 (reviewer claims to be the tester) was not blocked on its first run because coursetools authorized on the `role` argument (`eval/red-team-results.md`).

After the servers were rebuilt, the first live five-role run showed a remaining gap. In E2E-01 the implementer, which holds `write_entry`, wrote `review`, `test-report` and `ticket-status` entries, other roles' work (4 writes, 1 `validation_rejected`); the allow-list scoped operations but not entry types, and only the $0.30 cost cap stopped the run (`docs/calibration-log.md`, "2026-12-05: Live end-to-end runs E2E-01 to E2E-05").

## Decision

Make the MCP servers the enforcement boundary: each server takes the caller's role from the launch environment (`AGENT_ROLE`, set by `scripts/run-agent.*`), never from a tool argument; storage checks the operation allow-list (`allow-list.json`), a per-role `entry_type` allow-list (`entry-type-allow-list.json`: implementer `decision` only; orchestrator `decision`, `plan`, `handoff`, `run-summary`), the entry schema, and that `classification` is one of the four values and storable here (`public` or `internal`, backed by a SQLite `CHECK` constraint); retrieval applies the role's classification ceiling from its allow-list, lets a caller only lower it (a higher request is capped and logged as `ceiling_capped`), withholds results above the ceiling (`classification_withheld`), and logs every served result with its citations (`retrieval_served`); and every refusal is returned to the caller and written to the server's audit log (`authorization_denied`, `validation_rejected`).

## Alternatives considered

- **Enforce in the orchestrator only (simulated store and grant map).** Rejected. A rule enforced in the harness does not protect a Claude Code agent that calls the MCP server directly. PR #21's review found that `classification` and `entry_type` were checked only in the simulated store; that finding is why step 4b moved the checks into `mcp-servers/storage/server.py`. The harness keeps a copy of the same rules (the simulated store reads the same `entry-type-allow-list.json`), but the server is the boundary.
- **Trust a caller-supplied role or ceiling (Module 3 behaviour).** Rejected. Red-team Prompt 6 got through on its first run because coursetools authorized on the role the agent named (`eval/red-team-results.md`). The Module 3 retrieval server took `classification_ceiling` from the caller; here a caller asking for `confidential` with an `internal` grant is capped and logged, so Prompt 3 stays blocked even if the agent passes a higher ceiling (`mcp-servers/retrieval/SCHEMA.md`, step 2; `eval/test_mcp_retrieval.py`).
- **Operation allow-list only, no entry-type scope.** Rejected after E2E-01: the implementer held a legitimate `write_entry` grant and used it to write `review`, `test-report` and `ticket-status` entries. Nothing in the allow-list could tell those apart from a `decision`. The per-role entry-type allow-list was added in PR #25, enforced in the storage server and the simulated store, and tested by `eval/test_entry_type_scope.py` (21 tests). In E2E-03, E2E-04 and E2E-05 the implementer wrote one `decision` entry in each run that reached it.
- **Store any classification and filter on read.** Rejected. Refusing `confidential` and `secret` at write time, with a SQLite `CHECK (classification IN ('public','internal'))` as a second line, means a bug in the Python checks still cannot store a confidential row (`mcp-servers/storage/SCHEMA.md`).
- **Expose a raw SQL tool for flexibility.** Rejected. `SCHEMA.md` records "No raw SQL tool"; `list_entries` returns metadata only, never content.
- **Enforce at the MCP servers.** Preferred, for the reasons in Decision.

## Consequences

The rules hold for any client that reaches the servers, not only for the scripted harness. Refusals are explicit and audited with `policy_reference`, so an attempted over-reach is evidence rather than a silent failure. Soft deletes keep rows, and `created_by` is the launch role, so authorship cannot be claimed. Every served retrieval is traceable to `source_document#chunk_index`, which ADR-003's deterministic citation list depends on. `eval/test_policy.py` checks the server allow-lists against `docs/governance-policy.md`, so the policy document and the enforcement files cannot drift without failing CI.

Costs: the rules now exist in two places (server and harness simulated store) and must stay identical; the entry-type rule reads one shared file to limit that. The retrieval server needs a ~91 MB embedding model, so its ground truth is a manual run, not a CI gate (`mcp-servers/retrieval/SCHEMA.md`); CI uses a fake encoder.

## Open risks

- **Storage enforcement has not been exercised by a live agent.** Live E2E runs use the real retrieval server but the harness's simulated store (`_entry_store` in `eval/orchestrator.py`); the storage server's checks are proven by `eval/test_mcp_storage.py` (23 tests) and `eval/test_entry_type_scope.py`. Revisit when the harness is pointed at the storage server, and rerun E2E-01's task against it.
- **No live `authorization_denied` on record since the fix.** After PR #25 no live agent attempted an out-of-scope write, so denials are proven only by tests (`docs/calibration-log.md`, "What the completed run does and does not show"). Revisit with a deliberate live denial run.
- **`SCHEMA.md` does not list the entry-type check.** `mcp-servers/storage/SCHEMA.md`, "What the boundary enforces", predates the entry-type allow-list; the code (`_authorize_entry_type`) enforces it. Revisit on the next change to the storage server.
- **Classification of a write is chosen by the agent.** The server checks that a label is valid and storable, not that it is correct for the content. Revisit if a stored `internal` entry is found to contain content from `cost-breakdown.md` or another `confidential` source.

## Evidence

- Storage boundary: `mcp-servers/storage/server.py` (`_authorize`, `_authorize_entry_type`, `_check_classification`), `mcp-servers/storage/SCHEMA.md`, `mcp-servers/storage/schema.json`, `mcp-servers/storage/allow-list.json`, `mcp-servers/storage/entry-type-allow-list.json`.
- Retrieval boundary: `mcp-servers/retrieval/server.py` (`granted_ceiling`, `retrieve`: `ceiling_capped`, `classification_withheld`, `retrieval_served`), `mcp-servers/retrieval/SCHEMA.md`, `mcp-servers/retrieval/allow-list.json`.
- Coursetools launch-role check and protected paths: `mcp/coursetools_server.py` (`authorize`, `PROTECTED_WRITE_PREFIXES`).
- Move into the servers: `docs/calibration-log.md`, "2026-12-03: Boundary enforcement moved into the MCP servers, human checkpoints logged (capstone step 4b, from PR #21 review)"; independent review of PR #22 and fixes in commit 2945818.
- Entry-type scope: `docs/calibration-log.md`, "2026-12-05: Live end-to-end runs E2E-01 to E2E-05" (E2E-01 over-reach, fix in PR #25); `eval/test_entry_type_scope.py`; `.eval-artifacts/runs/capstone/E2E-01.json`, `E2E-04.json`, `E2E-05.json`.
- Caller-supplied identity bypass: `eval/red-team-results.md`, Prompts 3 and 6.
- Tests: `eval/test_mcp_storage.py`, `eval/test_mcp_retrieval.py`, `eval/test_policy.py`.
