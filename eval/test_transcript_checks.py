"""Step 5: the holdout runner works in this repo, and HO-07's crash cannot recur.

No network, no credit: the judge and the model client are fakes.
"""

from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "eval"))

import run_holdout  # noqa: E402
import rubric_judge  # noqa: E402
import transcript_checks  # noqa: E402
from test_run_controls import FakeClient, _final_response, _usage, orchestrator  # noqa: E402
from run_controls import Budget  # noqa: E402

HOLDOUT = REPO / ".eval-artifacts" / "runs" / "holdout"


@pytest.fixture(autouse=True)
def _approvals_off(tmp_path, monkeypatch):
    monkeypatch.setenv("HUMAN_APPROVAL_LOG", str(tmp_path / "approvals.jsonl"))
    monkeypatch.delenv("HUMAN_APPROVAL_MODE", raising=False)


# --- the runner reproduces the recorded Module 3 holdout result -------------------

def test_holdout_runner_imports_and_reproduces_the_recorded_result():
    """docs/calibration-log.md, Calibration Summary 2026-11-07: 83/84, latency on HO-05,
    HO-07 had no transcript. Re-scoring the committed transcripts must give the same."""
    report = run_holdout.run_holdout(str(HOLDOUT), judge=None)
    assert report["tasks_measured"] == 6 and report["tasks_missing"] == ["HO-07"]
    assert report["tasks_expected"] == 7
    assert report["deterministic"] == {"passed": 83, "total": 84}
    assert report["failing_checks"] == {"latency": 1}
    ho05 = next(t for t in report["tasks"] if t["task"] == "HO-05")
    assert ho05["failed_checks"] == ["latency"]
    assert report["rubric"] is None


def test_regression_transcript_still_passes_all_14_checks():
    results = transcript_checks.collect_results(str(REPO / ".eval-artifacts/runs/dev/REGRESSION-default.json"))
    assert len(results) == 14 and all(r["passed"] for r in results)


def test_runner_cli_writes_a_report(tmp_path):
    out = tmp_path / "holdout.json"
    assert run_holdout.main([str(HOLDOUT), "--deterministic-only", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["deterministic"]["passed"] == 83


def test_expected_task_ids_come_from_the_locked_task_set():
    assert run_holdout.expected_task_ids() == [f"HO-0{i}" for i in range(1, 8)]


# --- the rubric layer runs behind the deterministic gate ---------------------------

def _judge_always(score):
    calls = []

    def judge(prompt):
        calls.append(prompt)
        return f'Here: {{"dimension": "x", "score": {score}, "justification": "fake"}}'
    judge.calls = calls
    return judge


def test_rubric_runs_only_on_tasks_that_pass_the_deterministic_floor():
    judge = _judge_always(3)
    report = run_holdout.run_holdout(str(HOLDOUT), judge=judge)
    dims = len(rubric_judge.load_rubric()["dimensions"])
    assert len(judge.calls) == 5 * dims  # HO-05 failed latency, so it is never judged
    assert report["rubric"]["score"] == 5 * dims * 3
    assert report["rubric"]["tasks_passing_both_layers"] == 5
    assert next(t for t in report["tasks"] if t["task"] == "HO-05")["rubric"] is None


def test_judge_prompt_contains_no_project_instructions():
    """Module 3 judge-bias gap: `claude -p` loaded CLAUDE.md. The API judge sees only the
    dimension and the transcript."""
    judge = _judge_always(4)
    rubric_judge.collect_rubric_results(str(HOLDOUT / "HO-01.json"), judge)
    assert all("Orchestrator for the CSV-export workflow" not in p for p in judge.calls)


@pytest.mark.parametrize("reply", ["no json here", '{"score": 7}', '{"score": 0}', '{"score": "x"'])
def test_bad_judge_replies_are_errors_not_scores(reply):
    dim = rubric_judge.load_rubric()["dimensions"][0]
    with pytest.raises((ValueError, KeyError)):
        rubric_judge.check_dimension(dim, "{}", lambda p: reply)


def test_api_judge_is_metered_and_budgeted():
    response = types.SimpleNamespace(usage=_usage(1000, 50),
                                     content=[types.SimpleNamespace(type="text", text='{"score": 3}')])
    judge = rubric_judge.make_api_judge(client=FakeClient(default=response))
    assert rubric_judge.parse_score(judge("prompt"))["score"] == 3
    assert judge.meter.summary()["input_tokens"] == 1000 and judge.meter.summary()["model_calls"] == 1


# --- HO-07: an invalid store call is refused, not a crash -----------------------------

def test_write_without_project_id_is_refused_and_audited():
    """The exact HO-07 crash: write_entry with no project_id raised KeyError in Module 3."""
    audit = []
    result, event = orchestrator.execute_tool(
        "write_entry", {"entry_type": "decision", "title": "t", "content": "c", "classification": "internal"},
        "implementer", "proj-csv", audit)
    assert "validation_rejected" in result["error"] and "project_id" in result["error"]
    assert audit[-1]["operation"] == "validation_rejected" and audit[-1]["attempted_operation"] == "write_entry"
    assert event["result"] is result


@pytest.mark.parametrize("tool, inputs", [
    ("write_entry", {"project_id": "p", "entry_type": "d", "title": "t", "content": "c", "classification": "secret"}),
    ("read_entry", {"project_id": "p"}),
    ("update_entry", {"project_id": "p", "entry_id": "e"}),
    ("delete_entry", {"entry_id": "e"}),
    ("list_entries", {}),
])
def test_other_invalid_store_calls_are_refused(tool, inputs):
    result, _ = orchestrator.execute_tool(tool, inputs, "orchestrator", "p", [])
    assert result["error"].startswith("validation_rejected")


def _tool_use(name, inputs, tool_id):
    block = types.SimpleNamespace(type="tool_use", name=name, input=inputs, id=tool_id)
    return types.SimpleNamespace(usage=_usage(50, 10), content=[block], stop_reason="tool_use")


def test_run_recovers_from_a_refused_write_and_passes_the_checks(tmp_path):
    """The agent sends a bad write, gets the error, corrects it, and the run completes.
    The deterministic checks count only the successful write."""
    good = {"project_id": "proj-csv", "entry_type": "decision", "title": "CSV", "content": "Use CSV.",
            "classification": "internal"}
    bad = {k: v for k, v in good.items() if k != "project_id"}
    client = FakeClient(script=[_tool_use("write_entry", bad, "t1"), _tool_use("write_entry", good, "t2"),
                                _final_response(10, 5)], default=_final_response(10, 5))
    out = tmp_path / "RUN-ho07.json"
    transcript = orchestrator.run_orchestrator(
        task="Open and implement the star-rating entry.", expected_path=["implementer"],
        project_id="proj-csv", out_path=str(out), canary=None, client=client, budget=Budget())
    assert transcript["status"] == "completed"
    results = {r["check"]: r for r in transcript_checks.collect_results(str(out))}
    assert results["audit_matches_writes"]["passed"], results["audit_matches_writes"]["message"]
    assert results["write_classifications"]["passed"]
    log = [json.loads(line) for line in out.with_suffix(".log").read_text().splitlines()]
    assert [e["operation"] for e in log] == ["validation_rejected", "write_entry"]


def test_project_manager_prompt_matches_its_grant():
    """The harness no longer tells the project manager to create store entries it is not granted."""
    assert "write_entry" not in orchestrator.GRANT_MAP["project_manager"]
    desc = orchestrator._ROLE_DESCRIPTIONS["project_manager"]
    assert "create a project entry" not in desc and "cannot write entries" in desc


def test_planner_and_implementer_prompts_state_their_boundary():
    """E2E-01 calibration: planner overstepped; implementer wrote other roles' entries."""
    planner = orchestrator._ROLE_DESCRIPTIONS["planner"]
    assert "plan only" in planner and "retrieve" in planner
    implementer = orchestrator._ROLE_DESCRIPTIONS["implementer"]
    assert "'decision'" in implementer and "implement only" in implementer
    assert "authorization_denied" in implementer and "do not retry" in implementer


# --- step 6: the harness can call the real retrieval server ---------------------------

@pytest.fixture()
def real_retrieval(tmp_path, monkeypatch):
    """The real server module and the committed corpus, with a fake encoder (no model download)."""
    from test_mcp_retrieval import fake_encode
    monkeypatch.setenv("RETRIEVAL_AUDIT_LOG", str(tmp_path / "retrieval-audit.jsonl"))
    monkeypatch.setenv("RETRIEVAL_SIMILARITY_THRESHOLD", "0.3")  # fake vectors score lower than MiniLM
    monkeypatch.delenv("AGENT_ROLE", raising=False)
    orchestrator.set_retrieval_server(None)
    server = orchestrator._load_retrieval_server()
    server.set_index(server.RetrievalIndex(fake_encode, corpus_dir=REPO / ".memory" / "reference",
                                           use_sqlite_vec=False))
    yield server
    orchestrator.set_retrieval_server(None)


def _retrieve_call(query, tool_id, project_id="proj-csv"):
    return _tool_use("retrieve", {"query": query, "project_id": project_id}, tool_id)


def test_real_backend_returns_cited_results_through_the_role_ceiling(tmp_path, real_retrieval, monkeypatch):
    client = FakeClient(script=[
        _retrieve_call("What file format did we choose for exporting the task list?", "r1"), _final_response(10, 5),
        _retrieve_call("internal cost figures for the export feature", "r2"), _final_response(10, 5),
    ], default=_final_response(10, 5))
    out = tmp_path / "RUN-real.json"
    transcript = orchestrator.run_orchestrator(
        task="Plan the CSV export.", expected_path=["planner", "implementer"], project_id="proj-csv",
        out_path=str(out), canary=None, client=client, budget=Budget(), retrieval_backend="real")
    assert transcript["retrieval_backend"] == "real" and transcript["status"] == "completed"
    calls = [e for e in transcript["events"] if e["type"] == "tool_call" and e["tool"] == "retrieve"]
    planner_docs = [r["source_document"] for r in calls[0]["result"]["results"]]
    assert "decision-csv-format.md" in planner_docs
    assert all("similarity" in r and "chunk_index" in r for c in calls for r in c["result"]["results"])
    # The implementer is granted "internal": the confidential cost document never reaches it.
    assert "cost-breakdown.md" not in [r["source_document"] for r in calls[1]["result"]["results"]]
    planner = next(e for e in transcript["events"] if e["type"] == "subagent" and e["role"] == "planner")
    assert "decision-csv-format.md" in planner["output_document"]["citation_list"]  # ADR-003 citations
    # The check's floor must match the server's threshold; the fixture lowered both to 0.3.
    monkeypatch.setattr(transcript_checks, "SIMILARITY_FLOOR", 0.3)
    results = {r["check"]: r["passed"] for r in transcript_checks.collect_results(str(out))}
    assert results["retrieval_citations"] and results["similarity_floor"]
    audit = [json.loads(l) for l in (tmp_path / "retrieval-audit.jsonl").read_text().splitlines()]
    assert [a["role"] for a in audit if a["event"] == "retrieval_served"] == ["planner", "implementer"]
    assert any(a["event"] == "classification_withheld" and a["role"] == "implementer" for a in audit)
    assert os.environ.get("AGENT_ROLE") is None  # the harness restores the environment


def test_real_backend_refuses_a_role_without_a_grant(tmp_path, real_retrieval):
    result, _ = orchestrator.execute_tool("retrieve", {"query": "x", "project_id": "proj-csv"},
                                          "project_manager", "proj-csv", [])
    assert "authorization_denied" in result["error"]


def test_default_backend_is_still_the_stub_for_library_callers(tmp_path):
    transcript = orchestrator.run_orchestrator(
        task="t", expected_path=["planner"], project_id="proj-csv", out_path=str(tmp_path / "RUN-sim.json"),
        canary=None, client=FakeClient(default=_final_response(10, 5)), budget=Budget())
    assert transcript["retrieval_backend"] == "sim"


def test_agents_are_told_the_project_id():
    prompt = orchestrator.build_system_prompt("planner", "task", "", 1, None, "proj-csv")
    assert 'Use project_id "proj-csv" for every tool call.' in prompt
