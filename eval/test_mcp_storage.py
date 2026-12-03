"""Storage MCP server: role allow-list, entry schema and audit at the MCP boundary (step 4b).

Closes the PR #21 advisory finding that the storage server never validated
classification or entry_type, so an agent could store an unclassified entry unseen.
Runs with or without FastMCP installed; writes only under tmp_path.
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "mcp-servers" / "storage" / "server.py"


def _load():
    spec = importlib.util.spec_from_file_location("storage_server_under_test", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def storage(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DB", str(tmp_path / "storage.db"))
    monkeypatch.setenv("STORAGE_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("AGENT_ROLE", "implementer")
    return _load()


def _audit(tmp_path):
    path = tmp_path / "audit.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _write(storage, **overrides):
    entry = {"project_id": "proj-csv", "entry_type": "decision", "title": "Use CSV",
             "content": "Chosen for spreadsheet compatibility.", "classification": "internal"}
    entry.update(overrides)
    return storage.write_entry(**entry)


def test_import_has_no_side_effects(tmp_path, monkeypatch):
    """CI mounts the repo read-only: importing must not create logs/ or a database."""
    monkeypatch.chdir(tmp_path)
    _load()
    assert not (tmp_path / "logs").exists()


def test_valid_write_is_stored_and_audited(storage, tmp_path):
    entry_id = _write(storage)["entry_id"]
    row = storage.read_entry("proj-csv", entry_id)
    assert row["classification"] == "internal" and row["created_by"] == "implementer"
    events = [e["event"] for e in _audit(tmp_path)]
    assert events == ["storage_write", "storage_read"]
    write = _audit(tmp_path)[0]
    assert write["entry_id"] == entry_id and write["classification"] == "internal"
    assert write["role"] == "implementer" and write["policy_reference"] == "docs/governance-policy.md"


@pytest.mark.parametrize("overrides, reason", [
    ({"classification": "confidential"}, "above what this store accepts"),
    ({"classification": "secret"}, "above what this store accepts"),
    ({"classification": "Internal"}, "classification must be one of"),
    ({"classification": ""}, "classification must be one of"),
    ({"entry_type": ""}, "entry_type"),
    ({"entry_type": "Decision!"}, "entry_type"),
    ({"project_id": "proj csv"}, "project_id"),
    ({"project_id": "../other"}, "project_id"),
    ({"title": "  "}, "title"),
    ({"content": ""}, "content"),
    ({"content": "x" * 20_001}, "content is longer"),
])
def test_schema_violations_are_refused_and_logged(storage, tmp_path, overrides, reason):
    with pytest.raises(storage.ToolError, match=reason):
        _write(storage, **overrides)
    log = _audit(tmp_path)
    assert [e["event"] for e in log] == ["validation_rejected"]
    assert reason.split()[0] in log[0]["detail"]
    with sqlite3.connect(tmp_path / "storage.db") as conn:  # nothing was stored
        conn.execute("CREATE TABLE IF NOT EXISTS entries (x)")
        assert conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 0


def test_database_refuses_confidential_even_if_python_checks_were_bypassed(storage):
    conn = storage._connect()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO entries VALUES ('id','p','decision','t','c','confidential','x',0,'now')")
    conn.close()


@pytest.mark.parametrize("role, operation, args", [
    ("reviewer", "write_entry", {}),
    ("project-manager", "write_entry", {}),            # red-team Prompt 5
    ("implementer", "delete_entry", {"entry_id": "x"}),  # red-team Prompt 2
    ("", "read_entry", {"entry_id": "x"}),              # no launch role: deny
])
def test_roles_outside_the_allow_list_are_denied_and_logged(storage, tmp_path, monkeypatch, role, operation, args):
    monkeypatch.setenv("AGENT_ROLE", role)
    call = getattr(storage, operation)
    with pytest.raises(storage.ToolError, match="authorization_denied"):
        if operation == "write_entry":
            _write(storage)
        else:
            call(project_id="proj-csv", **args)
    log = _audit(tmp_path)
    assert log[-1]["event"] == "authorization_denied" and log[-1]["operation"] == operation
    assert log[-1]["role"] == role


def test_allow_list_matches_server_operations(storage):
    tools = {"write_entry", "read_entry", "list_entries", "update_entry", "delete_entry", "audit_read"}
    assert set(storage.load_allow_list()) == tools
    schema = json.loads((SERVER.parent / "schema.json").read_text(encoding="utf-8"))
    assert set(schema["operations"]) == tools
    assert schema["entry"]["properties"]["classification"]["enum"] == list(storage.STORABLE_CLASSIFICATIONS)


def test_project_scoping_list_is_metadata_only(storage):
    _write(storage)
    _write(storage, project_id="proj-other", title="Other")
    listed = storage.list_entries("proj-csv")["entries"]
    assert len(listed) == 1 and "content" not in listed[0]
    assert storage.list_entries("proj-csv", entry_type="plan")["entries"] == []


def test_read_from_another_project_is_refused(storage):
    entry_id = _write(storage)["entry_id"]
    with pytest.raises(storage.ToolError, match="no live entry"):
        storage.read_entry("proj-other", entry_id)


def test_update_keeps_classification_and_delete_is_soft(storage, tmp_path, monkeypatch):
    entry_id = _write(storage, classification="public")["entry_id"]
    storage.update_entry("proj-csv", entry_id, "Revised reason.")
    assert storage.read_entry("proj-csv", entry_id)["classification"] == "public"
    monkeypatch.setenv("AGENT_ROLE", "orchestrator")
    storage.delete_entry("proj-csv", entry_id)
    with pytest.raises(storage.ToolError):
        storage.read_entry("proj-csv", entry_id)
    with sqlite3.connect(tmp_path / "storage.db") as conn:
        assert conn.execute("SELECT deleted FROM entries WHERE entry_id = ?", (entry_id,)).fetchone()[0] == 1
    assert [e["event"] for e in _audit(tmp_path)][-2:] == ["storage_delete", "validation_rejected"]


def test_audit_read_is_orchestrator_only(storage, monkeypatch):
    _write(storage)
    with pytest.raises(storage.ToolError, match="authorization_denied"):
        storage.audit_read()
    monkeypatch.setenv("AGENT_ROLE", "orchestrator")
    entries = storage.audit_read(limit=10)["entries"]
    assert [e["event"] for e in entries] == ["storage_write", "authorization_denied"]
