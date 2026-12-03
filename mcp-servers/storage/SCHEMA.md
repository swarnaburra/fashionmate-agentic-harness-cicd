# Storage MCP server

Server name: `storage`. Code: `server.py`. Machine-readable schema: `schema.json`. Who may call what: `allow-list.json` (checked against `docs/governance-policy.md` by `eval/test_policy.py`).

Origin: the Module 3 SQLite server (`module_3/mcp/storage/server.py`) merged with this repo's role enforcement. Brought in at capstone step 4b (2026-12-03) because the earlier sample here was key/value only and never checked `classification` or `entry_type` at the MCP boundary (advisory review, PR #21).

## Run

```bash
# stdio, for MCP Inspector or a client that launches the process
AGENT_ROLE=implementer python3 mcp-servers/storage/server.py
# HTTP on port 8001 (scripts/start-mcp-servers.sh)
python3 mcp-servers/storage/server.py --port 8001
```

| Variable | Default | Meaning |
|---|---|---|
| `AGENT_ROLE` | empty (denied everything) | Launch role, set by `scripts/run-agent.*`. The caller cannot claim a different role. |
| `STORAGE_DB` | `logs/storage.db` | SQLite file (git-ignored) |
| `STORAGE_AUDIT_LOG` | `logs/storage-audit-log.jsonl` | Audit log (git-ignored) |

## What the boundary enforces

Every refusal is returned to the caller and written to the audit log.

| Check | Refusal event |
|---|---|
| Launch role is on the operation's allow-list | `authorization_denied` |
| `project_id` matches `^[A-Za-z0-9-]{1,64}$` | `validation_rejected` |
| `entry_type` matches `^[a-z][a-z0-9-]{0,39}$` | `validation_rejected` |
| `title` (max 200) and `content` (max 20,000) are non-empty | `validation_rejected` |
| `classification` is one of `public, internal, confidential, secret` | `validation_rejected` |
| `classification` is storable here: `public` or `internal` only | `validation_rejected` |
| Read, update or delete targets a live entry in the same project | `validation_rejected` |

The SQLite table also has a `CHECK (classification IN ('public','internal'))` constraint, so a bug in the Python checks still cannot store a confidential row.

## Operations

| Operation | Parameters | Returns | Audit event |
|---|---|---|---|
| `write_entry` | `project_id, entry_type, title, content, classification` | `{entry_id}` | `storage_write` |
| `read_entry` | `project_id, entry_id` | the entry | `storage_read` |
| `list_entries` | `project_id, entry_type?` | `{entries: [metadata only]}` | `storage_list` |
| `update_entry` | `project_id, entry_id, content` (classification is kept) | `{ok}` | `storage_update` |
| `delete_entry` | `project_id, entry_id` (soft delete) | `{ok, deleted}` | `storage_delete` |
| `audit_read` | `limit` (1-500) | last audit lines | none |

Audit line fields: `timestamp, event, operation, role, outcome, detail, project_id, entry_id, classification, policy_reference`.

## Design notes

- No raw SQL tool. `list_entries` never returns content.
- Soft deletes keep the row, so evidence survives a delete.
- `created_by` is the launch role, not a caller-supplied name (Module 3 trusted a caller-supplied `calling_role`; red-team Prompt 6 showed why the launch role is the one to trust).
- Tests: `eval/test_mcp_storage.py`.
