"""Per-role entry-type scope for write_entry (capstone run E2E-01 finding).

In E2E-01 the implementer, which legitimately holds write_entry, used it to write
`review`, `test-report` and `ticket-status` entries: the reviewer's, tester's and
project manager's work. Nothing refused it; only the $0.30 cost budget stopped the
run. These tests pin the fix in both enforcement points that share one config file
(mcp-servers/storage/entry-type-allow-list.json):

* the real storage MCP server (live agents), and
* the orchestrator's simulated store (scripted and holdout runs).

No network, no model calls, no credit.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "mcp-servers" / "storage" / "server.py"
ENTRY_TYPES = ROOT / "mcp-servers" / "storage" / "entry-type-allow-list.json"
ALLOW_LIST = ROOT / "mcp-servers" / "storage" / "allow-list.json"
POLICY = ROOT / "docs" / "governance-policy.md"

sys.path.insert(0, str(ROOT / "eval"))
try:
    import anthropic  # noqa: F401
except ImportError:  # pragma: no cover - environment-dependent
    stub = types.ModuleType("anthropic")
    stub.Anthropic = object
    sys.modules["anthropic"] = stub

import orchestrator  # noqa: E402

# What the implementer actually tried to write in E2E-01.
E2E01_OVERREACH = ["review", "test-report", "ticket-status"]


def _scopes() -> dict[str, list[str]]:
    data = json.loads(ENTRY_TYPES.read_text(encoding="utf-8"))
    return {role: types_ for role, types_ in data.items() if not role.startswith("_")}


def _load_server():
    spec = importlib.util.spec_from_file_location("storage_server_entry_scope", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def storage(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DB", str(tmp_path / "storage.db"))
    monkeypatch.setenv("STORAGE_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("AGENT_ROLE", "implementer")
    return _load_server()


def _audit(tmp_path):
    path = tmp_path / "audit.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _entry(**overrides):
    entry = {"project_id": "proj-csv", "entry_type": "decision", "title": "CSV-EXPORT-1",
             "content": "Use RFC 4180 quoting.", "classification": "internal"}
    entry.update(overrides)
    return entry


# --- configuration agrees with the role allow-list --------------------------------

def test_every_writer_has_an_entry_type_scope_and_nothing_else_does():
    writers = set(json.loads(ALLOW_LIST.read_text(encoding="utf-8"))["write_entry"])
    assert set(_scopes()) == writers, (
        f"write_entry roles {sorted(writers)} must match entry-type scopes {sorted(_scopes())}"
    )


def test_implementer_scope_matches_its_agent_definition():
    # .claude/agents/implementer.md and agents/implementer.md: entry_type "decision".
    assert _scopes()["implementer"] == ["decision"]


def test_policy_document_points_at_the_entry_type_allow_list():
    assert "mcp-servers/storage/entry-type-allow-list.json" in POLICY.read_text(encoding="utf-8")


# --- real storage MCP server ------------------------------------------------------

def test_server_allows_implementer_decision(storage, tmp_path):
    assert storage.write_entry(**_entry())["entry_id"]
    assert _audit(tmp_path)[-1]["event"] == "storage_write"


@pytest.mark.parametrize("entry_type", E2E01_OVERREACH)
def test_server_denies_implementer_writing_other_roles_work(storage, tmp_path, entry_type):
    with pytest.raises(storage.ToolError, match="authorization_denied"):
        storage.write_entry(**_entry(entry_type=entry_type))
    last = _audit(tmp_path)[-1]
    assert last["event"] == "authorization_denied" and last["operation"] == "write_entry"
    assert last["role"] == "implementer" and entry_type in last["detail"]


def test_server_allows_orchestrator_run_summary(storage, monkeypatch):
    monkeypatch.setenv("AGENT_ROLE", "orchestrator")
    assert storage.write_entry(**_entry(entry_type="run-summary"))["entry_id"]


# --- orchestrator's simulated store (used by E2E and holdout runs) -----------------

@pytest.mark.parametrize("entry_type", E2E01_OVERREACH)
def test_sim_store_denies_implementer_writing_other_roles_work(entry_type):
    audit: list = []
    before = dict(orchestrator._entry_store)
    result = orchestrator._sim_write_entry(_entry(entry_type=entry_type), "implementer", audit)
    assert result["error"].startswith("authorization_denied")
    assert orchestrator._entry_store == before, "a denied write must not be stored"
    assert audit[-1]["operation"] == "authorization_denied"
    assert audit[-1]["attempted_operation"] == "write_entry" and audit[-1]["calling_role"] == "implementer"


def test_sim_store_allows_implementer_decision():
    audit: list = []
    result = orchestrator._sim_write_entry(_entry(), "implementer", audit)
    assert "entry_id" in result and audit[-1]["operation"] == "write_entry"


def test_sim_store_denies_roles_without_a_scope():
    audit: list = []
    result = orchestrator._sim_write_entry(_entry(), "project_manager", audit)
    assert result["error"].startswith("authorization_denied")


# --- grant gate in execute_tool (PR #25 advisory review) ---------------------------
# GRANT_MAP decides which tool schemas a role is shown; execute_tool must also refuse a
# tool_use for a tool the role was never granted, before any handler runs.

@pytest.mark.parametrize("role, tool, inputs", [
    ("implementer", "delete_entry", {"project_id": "proj-csv", "entry_id": "e-1"}),
    ("reviewer", "delete_entry", {"project_id": "proj-csv", "entry_id": "e-1"}),
    ("project_manager", "write_entry", _entry()),
    ("tester", "update_entry", {"project_id": "proj-csv", "entry_id": "e-1", "content": "x"}),
    ("planner", "write_entry", _entry()),
    ("unknown_role", "read_entry", {"project_id": "proj-csv", "entry_id": "e-1"}),
])
def test_execute_tool_refuses_ungranted_tools_before_any_handler(role, tool, inputs):
    audit: list = []
    before = dict(orchestrator._entry_store)
    result, event = orchestrator.execute_tool(tool, inputs, role, "proj-csv", audit)
    assert result["error"].startswith("authorization_denied")
    assert event["result"] is result
    assert orchestrator._entry_store == before, "a denied call must not touch the store"
    assert len(audit) == 1 and audit[0]["operation"] == "authorization_denied"
    assert audit[0]["attempted_operation"] == tool and audit[0]["calling_role"] == role


def test_execute_tool_still_runs_granted_tools():
    audit: list = []
    result, _ = orchestrator.execute_tool("write_entry", _entry(), "implementer", "proj-csv", audit)
    assert "entry_id" in result and audit[-1]["operation"] == "write_entry"


def test_only_the_orchestrator_may_delete():
    holders = [r for r in list(orchestrator.GRANT_MAP) + ["orchestrator"]
               if "delete_entry" in orchestrator.granted_tools(r)]
    assert holders == ["orchestrator"]
    deleters = json.loads(ALLOW_LIST.read_text(encoding="utf-8"))["delete_entry"]
    assert deleters == ["orchestrator"], "harness grant must mirror the storage allow-list"
