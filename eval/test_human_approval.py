"""Human checkpoints are a logged gate (step 4b; docs/audit-log-template.md section 6)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "mcp"))

import human_approval  # noqa: E402


@pytest.fixture(autouse=True)
def _log(tmp_path, monkeypatch):
    monkeypatch.setenv("HUMAN_APPROVAL_LOG", str(tmp_path / "approvals.jsonl"))
    monkeypatch.delenv("HUMAN_APPROVAL_MODE", raising=False)
    return tmp_path / "approvals.jsonl"


def _lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("role, previous, expected", [
    ("implementer", ["planner"], "plan_approval"),
    ("implementer", [], None),                        # no plan to approve
    ("project_manager", ["planner", "tester"], "ticket_update"),
    ("project-manager", [], "ticket_update"),
    ("reviewer", ["planner", "implementer"], None),
    ("tester", ["planner"], None),
])
def test_checkpoint_placement(role, previous, expected):
    assert human_approval.checkpoint_before(role, previous) == expected


def test_record_writes_the_template_format(_log):
    entry = human_approval.record("plan_approval", "RUN-1", "approved", "engineering-lead", "matches PRD")
    assert _lines(_log) == [entry]
    assert set(entry) == {"timestamp", "event", "checkpoint", "run_id", "decision", "approver", "note"}
    assert entry["event"] == "human_approval"


@pytest.mark.parametrize("args, message", [
    (("deploy", "RUN-1", "approved", "engineering-lead"), "checkpoint"),
    (("plan_approval", "", "approved", "engineering-lead"), "run_id"),
    (("plan_approval", "RUN-1", "maybe", "engineering-lead"), "decision"),
    (("plan_approval", "RUN-1", "approved", "Jane Smith"), "role label"),  # no personal names
])
def test_invalid_records_are_refused(_log, args, message):
    with pytest.raises(ValueError, match=message):
        human_approval.record(*args)
    assert not _log.exists()


def test_only_approved_or_skipped_continue():
    assert human_approval.allowed({"decision": "approved"})
    assert human_approval.allowed({"decision": "skipped"})
    assert not human_approval.allowed({"decision": "rejected"})
    assert not human_approval.allowed({"decision": "changed"})


def test_default_mode_records_skipped_not_approved(_log):
    entry = human_approval.gate("plan_approval", "RUN-2", "plan", human_approval.decider_from_env())
    assert entry["decision"] == "skipped" and entry["approver"] == "no-human"


def test_file_mode_without_a_recorded_decision_rejects(monkeypatch):
    monkeypatch.setenv("HUMAN_APPROVAL_MODE", "file")
    entry = human_approval.gate("ticket_update", "RUN-3", "summary", human_approval.decider_from_env())
    assert entry["decision"] == "rejected" and not human_approval.allowed(entry)


def test_file_mode_uses_the_latest_recorded_decision(monkeypatch):
    monkeypatch.setenv("HUMAN_APPROVAL_MODE", "file")
    human_approval.record("ticket_update", "RUN-4", "rejected", "engineering-lead")
    human_approval.record("ticket_update", "RUN-4", "approved", "engineering-lead", "fixed")
    entry = human_approval.gate("ticket_update", "RUN-4", "summary", human_approval.decider_from_env())
    assert entry["decision"] == "approved"


def test_interactive_mode_treats_anything_but_yes_as_rejection():
    answers = iter(["n", "engineering-lead", ""])
    decision, approver, _ = human_approval.interactive_decider("plan_approval", "RUN-5", "plan",
                                                               ask=lambda _: next(answers))
    assert (decision, approver) == ("rejected", "engineering-lead")


def test_cli_record_and_check(_log, tmp_path):
    env = {"HUMAN_APPROVAL_LOG": str(_log), "PATH": ""}
    script = str(ROOT / "scripts" / "record_approval.py")
    run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True, env=env)  # noqa: E731
    assert run("check", "--checkpoint", "plan_approval", "--run-id", "RUN-6").returncode == 1
    rec = run("record", "--checkpoint", "plan_approval", "--run-id", "RUN-6", "--decision", "approved",
              "--approver", "engineering-lead")
    assert rec.returncode == 0, rec.stderr
    assert run("check", "--checkpoint", "plan_approval", "--run-id", "RUN-6").returncode == 0
    assert run("record", "--checkpoint", "plan_approval", "--run-id", "RUN-6", "--decision", "approved",
               "--approver", "Jane Smith").returncode == 2


# --- wired into the orchestrator harness -----------------------------------------

def _orchestrate(tmp_path, decider, path=("planner", "implementer", "tester")):
    # test_run_controls stubs `anthropic` when it is not installed and provides the fake client.
    from test_run_controls import FakeClient, _final_response, orchestrator
    from run_controls import Budget
    out = tmp_path / "RUN-approval.json"
    return orchestrator.run_orchestrator(
        task="Export tasks to CSV.", expected_path=list(path), project_id="proj-csv",
        out_path=str(out), canary=None, client=FakeClient(default=_final_response(10, 5)),
        budget=Budget(), approve=decider,
    )


def test_rejected_plan_stops_the_run_before_the_implementer(tmp_path, _log):
    transcript = _orchestrate(tmp_path, lambda c, r, s: ("rejected", "engineering-lead", "scope too wide"))
    assert transcript["status"] == "stopped" and transcript["escalated_to_human"] is True
    assert "plan_approval" in transcript["stop_reason"]
    roles = [e["role"] for e in transcript["events"] if e["type"] == "subagent"]
    assert roles == ["planner"]  # implementer never ran
    approvals = [e for e in transcript["events"] if e["type"] == "human_approval"]
    assert approvals[0]["decision"] == "rejected" and approvals[0]["run_id"] == "RUN-approval"
    assert _lines(_log)[0]["decision"] == "rejected"


def test_approved_plan_continues_and_is_recorded(tmp_path, _log):
    transcript = _orchestrate(tmp_path, lambda c, r, s: ("approved", "engineering-lead", ""))
    assert transcript["status"] == "completed"
    assert [e["role"] for e in transcript["events"] if e["type"] == "subagent"] == ["planner", "implementer", "tester"]
    assert [e["checkpoint"] for e in _lines(_log)] == ["plan_approval"]


# --- agents cannot forge the evidence ---------------------------------------------

def test_coursetools_file_write_refuses_protected_paths(tmp_path, monkeypatch):
    pytest.importorskip("fastmcp")
    monkeypatch.setenv("COURSETOOLS_ROOT", str(tmp_path))
    import importlib.util
    spec = importlib.util.spec_from_file_location("coursetools_under_test", ROOT / "mcp" / "coursetools_server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for path in ["logs/human-approvals.jsonl", "mcp/roles.allowlist.json", "mcp-servers/storage/allow-list.json",
                 ".github/workflows/ci.yml", "docs/governance-policy.md", ".claude/agents/orchestrator.md",
                 ".eval-artifacts/runs/dev/RUN-1.json", "logs"]:
        assert module.protected_reason(module.safe_path(path)) is not None, path
    for path in ["docs/run-summary.md", "src/export.py", ".memory/knowledge/brief.md", "logsheet.md"]:
        assert module.protected_reason(module.safe_path(path)) is None, path
    with pytest.raises(ValueError, match="escapes"):
        module.safe_path("../outside.txt")
    with pytest.raises(ValueError, match="escapes"):  # sibling folder sharing the root's name prefix
        module.safe_path(f"../{tmp_path.name}2/file.txt")
