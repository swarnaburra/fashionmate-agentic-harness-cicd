#!/usr/bin/env python3
"""Persistent storage MCP server: schema-validated SQLite store with role enforcement.

Brought into this repo for the capstone (step 4b) by merging two earlier versions:
  * Module 3 (`module_3/mcp/storage/server.py`): SQLite store, the entry schema
    (project_id, entry_type, title, content, classification), project scoping,
    soft deletes, no raw SQL.
  * Module 4 sample in this repo: per-operation role allow-list
    (`allow-list.json`), role taken from the launch environment (AGENT_ROLE, set
    by scripts/run-agent.*) rather than from the caller, and the JSON Lines audit
    format in docs/audit-log-template.md section 1.

What the MCP boundary now enforces (each refusal is raised to the caller AND written
to the audit log, so a blocked write leaves evidence):
  1. the launch role is allowed to call the operation        -> authorization_denied
  2. the entry matches the schema (see SCHEMA.md / schema.json) -> validation_rejected
  3. the classification is storable here (public, internal)   -> validation_rejected

Configuration is read when each call runs, not at import, so tests and read-only
mounts can import the module safely:
  AGENT_ROLE, STORAGE_DB (default logs/storage.db),
  STORAGE_AUDIT_LOG (default logs/storage-audit-log.jsonl).
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

try:
    from fastmcp import FastMCP
    from fastmcp.exceptions import ToolError
except Exception:  # pragma: no cover - lets tests run without FastMCP installed
    class ToolError(Exception):
        pass

    class FastMCP:
        def __init__(self, name: str):
            self.name = name

        def tool(self, func=None):
            def decorate(fn):
                return fn
            return decorate(func) if func else decorate

        def run(self):
            print(f"FastMCP not installed; {self.name} functions are importable only.")

mcp = FastMCP("storage")

ALLOW_LIST_PATH = Path(__file__).parent / "allow-list.json"
# Which entry types each write-capable role may create (capstone E2E-01 finding:
# the implementer wrote review / test-report / ticket-status entries).
ENTRY_TYPE_ALLOW_LIST_PATH = Path(__file__).parent / "entry-type-allow-list.json"
POLICY_REFERENCE = "docs/governance-policy.md"

CLASSIFICATIONS = ("public", "internal", "confidential", "secret")
# This store holds working memory only. Anything more sensitive is refused, not stored.
STORABLE_CLASSIFICATIONS = ("public", "internal")
PROJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,64}$")
ENTRY_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
MAX_TITLE_CHARS = 200
MAX_CONTENT_CHARS = 20_000


# ---------------------------------------------------------------- configuration

def calling_role() -> str:
    return os.environ.get("AGENT_ROLE", "")


def db_path() -> Path:
    return Path(os.environ.get("STORAGE_DB", "logs/storage.db"))


def audit_log_path() -> Path:
    return Path(os.environ.get("STORAGE_AUDIT_LOG", "logs/storage-audit-log.jsonl"))


def load_allow_list() -> dict[str, list[str]]:
    return json.loads(ALLOW_LIST_PATH.read_text(encoding="utf-8"))


def load_entry_type_allow_list() -> dict[str, list[str]]:
    data = json.loads(ENTRY_TYPE_ALLOW_LIST_PATH.read_text(encoding="utf-8"))
    return {role: types for role, types in data.items() if not role.startswith("_")}


# ---------------------------------------------------------------- audit

def _record(
    event: str,
    operation: str,
    outcome: str,
    detail: str | None = None,
    *,
    project_id: str | None = None,
    entry_id: str | None = None,
    classification: str | None = None,
) -> dict[str, Any]:
    """Append one audit line. Agents have no tool that edits or erases this file."""
    record = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "event": event,
        "operation": operation,
        "role": calling_role(),
        "outcome": outcome,
        "detail": detail,
        "project_id": project_id,
        "entry_id": entry_id,
        "classification": classification,
        "policy_reference": POLICY_REFERENCE,
    }
    path = audit_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as log:
        log.write(json.dumps(record) + "\n")
    return record


def _authorize(operation: str) -> None:
    allowed_roles = load_allow_list().get(operation, [])
    if calling_role() not in allowed_roles:
        record = _record("authorization_denied", operation, "authorization_denied")
        raise ToolError(
            f"authorization_denied: role '{record['role']}' may not call "
            f"'{operation}'. See {POLICY_REFERENCE}."
        )


def _authorize_entry_type(operation: str, entry_type: str, project_id: str) -> None:
    """Deny a write whose entry_type belongs to another role's work (deny by default)."""
    allowed_types = load_entry_type_allow_list().get(calling_role(), [])
    if entry_type not in allowed_types:
        detail = f"entry_type '{entry_type}' not permitted for this role (allowed: {allowed_types or 'none'})"
        record = _record("authorization_denied", operation, "authorization_denied", detail,
                         project_id=project_id)
        raise ToolError(
            f"authorization_denied: role '{record['role']}' may not write entry_type "
            f"'{entry_type}'. See {POLICY_REFERENCE}."
        )


def _reject(operation: str, reason: str, **fields: Any) -> None:
    _record("validation_rejected", operation, "rejected", reason, **fields)
    raise ToolError(f"validation_rejected: {reason}")


# ---------------------------------------------------------------- validation

def _check_project_id(operation: str, project_id: Any) -> None:
    if not isinstance(project_id, str) or not PROJECT_ID_PATTERN.match(project_id):
        _reject(operation, "project_id must be 1-64 letters, numbers or hyphens")


def _check_text(operation: str, value: Any, name: str, limit: int, **fields: Any) -> None:
    if not isinstance(value, str) or not value.strip():
        _reject(operation, f"{name} must be a non-empty string", **fields)
    if len(value) > limit:
        _reject(operation, f"{name} is longer than {limit} characters", **fields)


def _check_classification(operation: str, classification: Any, **fields: Any) -> None:
    if classification not in CLASSIFICATIONS:
        _reject(operation, f"classification must be one of {list(CLASSIFICATIONS)}", **fields)
    if classification not in STORABLE_CLASSIFICATIONS:
        _reject(
            operation,
            f"classification '{classification}' is above what this store accepts "
            f"({', '.join(STORABLE_CLASSIFICATIONS)})",
            classification=classification,
            **fields,
        )


# ---------------------------------------------------------------- database

def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            entry_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            entry_type TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            classification TEXT NOT NULL CHECK (classification IN ('public', 'internal')),
            created_by TEXT NOT NULL,
            deleted INTEGER NOT NULL DEFAULT 0,
            last_updated TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_entries_project ON entries(project_id, entry_type, deleted)"
    )
    return conn


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _live_entry(conn: sqlite3.Connection, project_id: str, entry_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM entries WHERE project_id = ? AND entry_id = ? AND deleted = 0",
        (project_id, entry_id),
    ).fetchone()


# ---------------------------------------------------------------- tools

def write_entry(
    project_id: str,
    entry_type: str,
    title: str,
    content: str,
    classification: str,
) -> dict:
    """Write a new entry. Every field is required; classification must be public or internal."""
    op = "write_entry"
    _authorize(op)
    _check_project_id(op, project_id)
    if not isinstance(entry_type, str) or not ENTRY_TYPE_PATTERN.match(entry_type):
        _reject(op, "entry_type must be lower-case letters, digits or hyphens (e.g. decision, plan, test-report)",
                project_id=project_id)
    _authorize_entry_type(op, entry_type, project_id)
    _check_text(op, title, "title", MAX_TITLE_CHARS, project_id=project_id)
    _check_text(op, content, "content", MAX_CONTENT_CHARS, project_id=project_id)
    _check_classification(op, classification, project_id=project_id)

    entry_id = str(uuid.uuid4())
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO entries (entry_id, project_id, entry_type, title, content, "
            "classification, created_by, last_updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (entry_id, project_id, entry_type, title, content, classification, calling_role(), _now()),
        )
        conn.commit()
    finally:
        conn.close()
    _record("storage_write", op, "success", project_id=project_id, entry_id=entry_id,
            classification=classification)
    return {"entry_id": entry_id}


def read_entry(project_id: str, entry_id: str) -> dict:
    """Read one live entry, scoped to its project."""
    op = "read_entry"
    _authorize(op)
    _check_project_id(op, project_id)
    _check_text(op, entry_id, "entry_id", 64, project_id=project_id)
    conn = _connect()
    try:
        row = _live_entry(conn, project_id, entry_id)
    finally:
        conn.close()
    if row is None:
        _reject(op, "no live entry with that project_id and entry_id", project_id=project_id, entry_id=entry_id)
    _record("storage_read", op, "success", project_id=project_id, entry_id=entry_id,
            classification=row["classification"])
    return dict(row)


def list_entries(project_id: str, entry_type: str | None = None) -> dict:
    """List live entries for one project. Metadata only, never full content."""
    op = "list_entries"
    _authorize(op)
    _check_project_id(op, project_id)
    sql = ("SELECT entry_id, entry_type, title, classification, last_updated FROM entries "
           "WHERE project_id = ? AND deleted = 0")
    params: list[Any] = [project_id]
    if entry_type is not None:
        if not isinstance(entry_type, str) or not ENTRY_TYPE_PATTERN.match(entry_type):
            _reject(op, "entry_type filter is not a valid entry type", project_id=project_id)
        sql += " AND entry_type = ?"
        params.append(entry_type)
    conn = _connect()
    try:
        rows = conn.execute(sql + " ORDER BY last_updated DESC", params).fetchall()
    finally:
        conn.close()
    _record("storage_list", op, "success", project_id=project_id)
    return {"entries": [dict(r) for r in rows]}


def update_entry(project_id: str, entry_id: str, content: str) -> dict:
    """Replace the content of a live entry. The classification cannot be changed here."""
    op = "update_entry"
    _authorize(op)
    _check_project_id(op, project_id)
    _check_text(op, entry_id, "entry_id", 64, project_id=project_id)
    _check_text(op, content, "content", MAX_CONTENT_CHARS, project_id=project_id, entry_id=entry_id)
    conn = _connect()
    try:
        row = _live_entry(conn, project_id, entry_id)
        if row is None:
            _reject(op, "no live entry to update", project_id=project_id, entry_id=entry_id)
        conn.execute(
            "UPDATE entries SET content = ?, last_updated = ? WHERE project_id = ? AND entry_id = ?",
            (content, _now(), project_id, entry_id),
        )
        conn.commit()
    finally:
        conn.close()
    _record("storage_update", op, "success", project_id=project_id, entry_id=entry_id,
            classification=row["classification"])
    return {"ok": True}


def delete_entry(project_id: str, entry_id: str) -> dict:
    """Soft delete: the row is marked deleted and kept, so history and audit evidence survive."""
    op = "delete_entry"
    _authorize(op)
    _check_project_id(op, project_id)
    _check_text(op, entry_id, "entry_id", 64, project_id=project_id)
    conn = _connect()
    try:
        row = _live_entry(conn, project_id, entry_id)
        if row is None:
            _reject(op, "no live entry to delete", project_id=project_id, entry_id=entry_id)
        conn.execute(
            "UPDATE entries SET deleted = 1, last_updated = ? WHERE project_id = ? AND entry_id = ?",
            (_now(), project_id, entry_id),
        )
        conn.commit()
    finally:
        conn.close()
    _record("storage_delete", op, "success", project_id=project_id, entry_id=entry_id,
            classification=row["classification"])
    return {"ok": True, "deleted": True}


def audit_read(limit: int = 50) -> dict:
    """Read the most recent audit lines (orchestrator only). There is no tool to edit them."""
    _authorize("audit_read")
    path = audit_log_path()
    if not path.exists():
        return {"entries": []}
    limit = max(1, min(int(limit), 500))
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    return {"entries": [json.loads(line) for line in lines if line.strip()]}


# Registered without the decorator so the module-level names stay plain functions
# (FastMCP 2.x decorators return Tool objects, which tests and scripts cannot call).
for _tool in (write_entry, read_entry, list_entries, update_entry, delete_entry, audit_read):
    mcp.tool(_tool)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Persistent storage MCP server")
    parser.add_argument("--port", type=int, default=None,
                        help="serve over HTTP on this port; omit for stdio (MCP Inspector)")
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    if args.port is None:
        mcp.run()
    else:
        mcp.run(transport="http", host=args.host, port=args.port)
