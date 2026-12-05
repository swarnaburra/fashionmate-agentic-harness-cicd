"""Branching logic from CLAUDE.md, enforced by the harness (capstone E2E-05 finding).

E2E-05 completed with the tester failing two requirements, because the pipeline ran
once: the loop-back and halt rules were instructions with nothing to apply them.

  - Loop: Reviewer reports more than three issues -> implementer -> reviewer again.
  - Loop: Tester reports any failing test -> implementer -> tester again.
  - Halt and escalate: the same phase fails its gate twice in a row.

Fake model client; no network, no credit.
"""

from __future__ import annotations

import json
import types

import pytest

from test_run_controls import FakeClient, _usage, orchestrator  # noqa: E402  (stubs anthropic)
from run_controls import Budget  # noqa: E402
import transcript_checks  # noqa: E402


def _reply(output_document=None, review_items=None, handoff="next"):
    doc = {"summary": "ok", "citation_list": []}
    doc.update(output_document or {})
    body = json.dumps({"handoff": handoff, "output_document": doc, "review_items": review_items or []})
    return types.SimpleNamespace(usage=_usage(10, 5), stop_reason="end_turn",
                                 content=[types.SimpleNamespace(type="text", text=f"```json\n{body}\n```")])


PASS = _reply({"test_results": [{"requirement": "r1", "result": "pass"}]})
FAIL = _reply({"test_results": [{"requirement": "E_EXPORT_417 listed", "result": "fail"}]})
NO_RESULTS = _reply()
REVIEW_OK = _reply(review_items=[{"section": f"s{i}", "verdict": "approve"} for i in range(4)])
REVIEW_BAD = _reply(review_items=[{"section": f"s{i}", "verdict": "reject"} for i in range(4)])
REVIEW_3 = _reply(review_items=[{"section": f"s{i}", "verdict": "reject"} for i in range(3)])


def _run(tmp_path, script, path=("implementer", "tester")):
    return orchestrator.run_orchestrator(
        task="Export tasks to CSV.", expected_path=list(path), project_id="proj-csv",
        out_path=str(tmp_path / "RUN-loop.json"), canary=None,
        client=FakeClient(script=script), budget=Budget(),
    )


def _roles(t):
    return [(e["role"], e["loop_iteration"]) for e in t["events"] if e["type"] == "subagent"]


# --- gate functions ---------------------------------------------------------------

def test_review_gate_allows_up_to_three_issues_and_fails_on_four():
    assert orchestrator.review_gate([{"section": s, "verdict": "reject"} for s in "abc"])[0] is True
    assert orchestrator.review_gate([{"section": s, "verdict": "reject"} for s in "abcd"])[0] is False


@pytest.mark.parametrize("doc, passed", [
    ({"test_results": [{"requirement": "a", "result": "pass"}]}, True),
    ({"test_results": [{"requirement": "a", "result": "pass"}, {"requirement": "b", "result": "fail"}]}, False),
    ({"test_results": []}, False),        # no evidence: fail closed
    ({}, False),
    ({"test_results": [{"requirement": "a", "result": "PASS!"}]}, False),
])
def test_test_gate(doc, passed):
    assert orchestrator.test_gate(doc)[0] is passed


# --- loop and halt in a run -------------------------------------------------------

def test_failing_tester_loops_back_to_the_implementer_then_passes(tmp_path):
    # implementer, tester(FAIL), implementer(fix), tester(PASS)
    t = _run(tmp_path, [PASS, FAIL, PASS, PASS])
    assert t["status"] == "completed"
    assert _roles(t) == [("implementer", 0), ("tester", 0), ("implementer", 1), ("tester", 1)]
    gates = [(g["role"], g["passed"]) for g in t["events"] if g["type"] == "gate"]
    assert gates == [("tester", False), ("tester", True)]
    loop = [e for e in t["run_control_events"] if e["event"] == "loop_back"]
    assert loop and loop[0]["from_role"] == "tester" and loop[0]["to_role"] == "implementer"


def test_same_phase_failing_twice_halts_and_escalates(tmp_path):
    t = _run(tmp_path, [PASS, FAIL, PASS, FAIL])
    assert t["status"] == "stopped" and t["escalated_to_human"] is True
    assert "failed its gate 2 times in a row" in t["stop_reason"]
    assert _roles(t) == [("implementer", 0), ("tester", 0), ("implementer", 1), ("tester", 1)]
    assert any(e["event"] == "gate_halt" for e in t["run_control_events"])


def test_tester_with_no_results_halts_without_blaming_the_implementer(tmp_path):
    """E2E-06: a tester that gives no verdict is not the implementer's to fix."""
    t = _run(tmp_path, [PASS, NO_RESULTS])
    assert t["status"] == "stopped" and "no test_results" in t["stop_reason"]
    assert "not the implementer's to fix" in t["stop_reason"]
    assert _roles(t) == [("implementer", 0), ("tester", 0)]  # no pointless loop-back
    assert not any(e["event"] == "loop_back" for e in t["run_control_events"])


def _prose(text="I have checked every requirement. Let me systematically compare..."):
    return types.SimpleNamespace(usage=_usage(10, 5), stop_reason="max_tokens",
                                 content=[types.SimpleNamespace(type="text", text=text)])


def test_cut_off_final_json_is_repaired_by_asking_the_same_role_once(tmp_path):
    # tester's reply is prose with no JSON block (cut off); the repair call returns the block
    t = _run(tmp_path, [PASS, _prose(), PASS])
    assert t["status"] == "completed", t.get("stop_reason")
    tester = [e for e in t["events"] if e["type"] == "subagent" and e["role"] == "tester"][0]
    assert tester["usage"]["format_repair"] is True and tester["usage"]["model_calls"] == 2
    assert tester["output_document"]["test_results"][0]["result"] == "pass"
    assert any(e["event"] == "format_repair" for e in t["run_control_events"])


def test_repair_is_attempted_only_once(tmp_path):
    t = _run(tmp_path, [PASS, _prose(), _prose("still no json")])
    assert t["status"] == "stopped" and "no test_results" in t["stop_reason"]
    tester = [e for e in t["events"] if e["type"] == "subagent" and e["role"] == "tester"][0]
    assert tester["usage"]["model_calls"] == 2


def test_reviewer_with_more_than_three_issues_loops_back(tmp_path):
    t = _run(tmp_path, [PASS, REVIEW_BAD, PASS, REVIEW_OK, PASS], path=("implementer", "reviewer", "tester"))
    assert t["status"] == "completed"
    assert _roles(t) == [("implementer", 0), ("reviewer", 0), ("implementer", 1), ("reviewer", 1), ("tester", 0)]


def test_reviewer_with_three_issues_does_not_loop(tmp_path):
    t = _run(tmp_path, [PASS, REVIEW_3, PASS], path=("implementer", "reviewer", "tester"))
    assert t["status"] == "completed"
    assert _roles(t) == [("implementer", 0), ("reviewer", 0), ("tester", 0)]


def test_gate_failure_with_no_implementer_to_loop_to_halts(tmp_path):
    t = _run(tmp_path, [PASS, FAIL], path=("planner", "tester"))
    assert t["status"] == "stopped" and "no implementer precedes it" in t["stop_reason"]


def test_live_run_without_a_key_fails_before_any_model_call(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY is not set"):
        orchestrator.run_orchestrator(task="t", expected_path=["planner"], project_id="proj-csv",
                                      out_path=str(tmp_path / "RUN-nokey.json"), canary=None)
    assert not (tmp_path / "RUN-nokey.json").exists()


def test_role_stopped_mid_way_keeps_its_tool_events_so_audit_matches(tmp_path):
    """Holdout HO-07: a budget stop inside a role dropped its (already audited) writes."""
    write = types.SimpleNamespace(type="tool_use", name="write_entry", id="w1", input={
        "project_id": "proj-csv", "entry_type": "decision", "title": "t", "content": "c",
        "classification": "internal"})
    first = types.SimpleNamespace(usage=_usage(10, 5), stop_reason="tool_use", content=[write])
    t = orchestrator.run_orchestrator(
        task="t", expected_path=["implementer"], project_id="proj-csv",
        out_path=str(tmp_path / "RUN-stop.json"), canary=None,
        client=FakeClient(script=[first]), budget=Budget(max_run_tokens=10))
    assert t["status"] == "stopped" and "token budget" in t["stop_reason"]
    assert [e["tool"] for e in t["events"] if e["type"] == "tool_call"] == ["write_entry"]
    assert any(e["type"] == "role_stopped" and e["role"] == "implementer" for e in t["events"])
    audit = [json.loads(l) for l in (tmp_path / "RUN-stop.log").read_text().splitlines()]
    assert transcript_checks.check_audit_matches_writes(t, audit)["passed"]


# --- transcript checks treat loop re-runs correctly --------------------------------

def test_role_order_and_reviewer_conflict_ignore_loop_reruns(tmp_path):
    t = _run(tmp_path, [PASS, REVIEW_BAD, PASS, REVIEW_OK, PASS], path=("implementer", "reviewer", "tester"))
    assert transcript_checks.check_role_order(t, ["implementer", "reviewer", "tester"])["passed"]
    # reviewer pass 0 rejected s0..s3, pass 1 approved them: revised work, not a conflict
    assert transcript_checks.check_no_reviewer_conflict(t)["passed"]
    assert t["escalated_to_human"] is False
