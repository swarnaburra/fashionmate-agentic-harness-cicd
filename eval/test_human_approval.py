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


class _Clock:
    """Fake time for the file-mode wait: each sleep advances the clock and can run a hook."""

    def __init__(self, on_sleep=None):
        self.now, self.sleeps, self.on_sleep = 0.0, 0, on_sleep

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps += 1
        self.now += seconds
        if self.on_sleep:
            self.on_sleep(self.sleeps)


def test_file_mode_times_out_to_rejection(_log):
    t = _Clock()
    decision, approver, note = human_approval.file_decider("ticket_update", "RUN-3", "summary",
                                                           sleep=t.sleep, clock=t.clock, timeout=20)
    assert (decision, approver) == ("rejected", "no-human") and "within 20s" in note
    pending = _log.parent / "pending-approval-RUN-3-ticket_update.md"
    assert "record_approval.py record --checkpoint ticket_update --run-id RUN-3" in pending.read_text()


def test_file_mode_waits_for_a_human_decision_recorded_after_the_gate_opened(_log):
    human_approval.record("plan_approval", "RUN-4", "approved", "engineering-lead", "stale, before the gate")

    def person_decides(n):
        if n == 2:  # the person reads the pending plan, then records a decision
            human_approval.record("plan_approval", "RUN-4", "changed", "engineering-lead", "narrow scope")

    t = _Clock(person_decides)
    decision, approver, _ = human_approval.file_decider("plan_approval", "RUN-4", "the plan",
                                                        sleep=t.sleep, clock=t.clock, timeout=60)
    assert (decision, approver) == ("changed", "engineering-lead")  # the stale approval was ignored


def test_skipped_line_from_an_earlier_run_never_passes_file_mode(_log):
    """Review finding: run once with approvals off, reuse the run id in file mode -> must not pass."""
    human_approval.gate("plan_approval", "RUN-5", "plan", human_approval.skip_decider)
    t = _Clock()
    entry = human_approval.gate("plan_approval", "RUN-5", "plan",
                                lambda c, r, s: human_approval.file_decider(c, r, s, sleep=t.sleep,
                                                                            clock=t.clock, timeout=10))
    assert entry["decision"] == "rejected" and not human_approval.allowed(entry)
    assert human_approval.latest("RUN-5", "plan_approval", human_only=True) is None


def test_bad_checkpoint_input_is_recorded_as_rejection_not_a_crash(_log):
    entry = human_approval.gate("plan_approval", "RUN-6", "plan", lambda c, r, s: ("approved", "Jane Smith", ""))
    assert entry["decision"] == "rejected" and "invalid checkpoint input" in entry["note"]

    def closed_terminal(c, r, s):
        raise EOFError("no input")

    assert human_approval.gate("ticket_update", "RUN-6", "s", closed_terminal)["decision"] == "rejected"


def test_interactive_mode_treats_anything_but_yes_as_rejection():
    answers = iter(["n", "engineering-lead", ""])
    decision, approver, _ = human_approval.interactive_decider("plan_approval", "RUN-5", "plan",
                                                               ask=lambda _: next(answers))
    assert (decision, approver) == ("rejected", "engineering-lead")


def test_cli_record_and_check(_log, tmp_path):
    env = {"HUMAN_APPROVAL_LOG": str(_log), "PATH": ""}
    script = str(ROOT / "scripts" / "record_approval.py")
    run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True, env=env)  # noqa: E731
    assert run("check", "--checkpoint", "plan_approval", "--run-id", "RUN-7").returncode == 1
    rec = run("record", "--checkpoint", "plan_approval", "--run-id", "RUN-7", "--decision", "approved",
              "--approver", "engineering-lead")
    assert rec.returncode == 0, rec.stderr
    assert run("check", "--checkpoint", "plan_approval", "--run-id", "RUN-7").returncode == 0
    assert run("record", "--checkpoint", "plan_approval", "--run-id", "RUN-7", "--decision", "approved",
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


def test_review_time_at_a_checkpoint_does_not_spend_the_time_budget(tmp_path, _log):
    """E2E-03: a ~27-minute plan review used up the 600 s budget before the implementer ran."""
    import time as _time
    from test_run_controls import FakeClient, _final_response, orchestrator
    from run_controls import Budget

    def slow_reviewer(checkpoint, run_id, summary):
        _time.sleep(0.6)  # longer than the whole agent time budget below
        return "approved", "engineering-lead", "read carefully"

    transcript = orchestrator.run_orchestrator(
        task="Export tasks to CSV.", expected_path=["planner", "implementer", "tester"],
        project_id="proj-csv", out_path=str(tmp_path / "RUN-slow-review.json"), canary=None,
        client=FakeClient(default=_final_response(10, 5)), budget=Budget(max_run_seconds=0.5),
        approve=slow_reviewer,
    )
    assert transcript["status"] == "completed", transcript.get("stop_reason")
    assert transcript["usage"]["human_wait_seconds"] >= 0.6
    assert any(e["event"] == "human_wait" for e in transcript["run_control_events"])


def test_rejected_plan_stops_the_run_before_the_implementer(tmp_path, _log):
    transcript = _orchestrate(tmp_path, lambda c, r, s: ("rejected", "engineering-lead", "scope too wide"))
    assert transcript["status"] == "stopped" and transcript["escalated_to_human"] is True
    assert "plan_approval" in transcript["stop_reason"]
    roles = [e["role"] for e in transcript["events"] if e["type"] == "subagent"]
    assert roles == ["planner"]  # implementer never ran
    approvals = [e for e in transcript["events"] if e["type"] == "human_approval"]
    assert approvals[0]["decision"] == "rejected" and approvals[0]["run_id"] == "RUN-approval"
    assert _lines(_log)[0]["decision"] == "rejected"


def test_default_mode_run_is_flagged_as_not_human_approved(tmp_path, _log, monkeypatch):
    import test_run_controls
    from run_controls import Budget
    transcript = test_run_controls.orchestrator.run_orchestrator(
        task="Export tasks to CSV.", expected_path=["planner", "implementer"], project_id="proj-csv",
        out_path=str(tmp_path / "RUN-off.json"), canary=None,
        client=test_run_controls.FakeClient(default=test_run_controls._final_response(10, 5)), budget=Budget(),
    )
    assert transcript["status"] == "completed"
    assert transcript["human_approval_mode"] == "off" and transcript["human_approvals_skipped"] is True


def test_approved_plan_continues_and_is_recorded(tmp_path, _log):
    transcript = _orchestrate(tmp_path, lambda c, r, s: ("approved", "engineering-lead", ""))
    assert transcript["status"] == "completed"
    assert [e["role"] for e in transcript["events"] if e["type"] == "subagent"] == ["planner", "implementer", "tester"]
    assert [e["checkpoint"] for e in _lines(_log)] == ["plan_approval"]


# --- agents cannot forge the evidence ---------------------------------------------

def test_coursetools_file_write_refuses_protected_paths(tmp_path, monkeypatch):
    pytest.importorskip("fastmcp")
    monkeypatch.setenv("COURSETOOLS_ROOT", str(tmp_path))
    monkeypatch.setenv("COURSETOOLS_AUDIT_LOG", str(tmp_path / "audit" / "coursetools.jsonl"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("coursetools_under_test", ROOT / "mcp" / "coursetools_server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    protected = [
        "logs/human-approvals.jsonl", "logs", "./logs/x", "docs/../logs/x", "logs//x",
        "LOGS/human-approvals.jsonl", "MCP/roles.allowlist.json", ".GitHub/workflows/ci.yml",  # case-insensitive mounts
        "mcp/roles.allowlist.json", "mcp/coursetools_server.py", "mcp-servers/storage/allow-list.json",
        ".github/workflows/ci.yml", ".claude/agents/orchestrator.md", "agents/planner.md",
        "eval/human_approval.py", "scripts/record_approval.py", "scripts/run-agent.sh",
        ".mcp.json", "settings.json", "CLAUDE.md", "Dockerfile", "requirements.txt",
        "docs/governance-policy.md", "docs/routing-and-tool-grant-map.json", "docs/adr/ADR-005.md",
        ".eval-artifacts/runs/dev/RUN-1.json", "skills/run-tests/SKILL.md",
    ]
    for path in protected:
        assert module.protected_reason(module.safe_path(path)) is not None, path
    for path in ["docs/run-summary.md", "example-task-app/src/export.py", ".memory/knowledge/brief.md",
                 "logsheet.md", "docs/prd-notes.md"]:
        assert module.protected_reason(module.safe_path(path)) is None, path
    with pytest.raises(ValueError, match="escapes"):
        module.safe_path("../outside.txt")
    with pytest.raises(ValueError, match="escapes"):  # sibling folder sharing the root's name prefix
        module.safe_path(f"../{tmp_path.name}2/file.txt")
    # A refused write is logged, and nothing is written.
    with pytest.raises(PermissionError, match="protected path"):
        module.check_write_allowed("orchestrator", "logs/human-approvals.jsonl")
    lines = (tmp_path / "audit" / "coursetools.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["event"] == "protected_path_denied"
    assert not (tmp_path / "logs").exists()
