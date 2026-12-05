"""Tests for the reliability and cost controls (eval/run_controls.py) and their
wiring into eval/orchestrator.py. No network, no model calls, no credit: the
orchestrator is driven by a fake client that returns scripted responses.

Covers capstone Workstream 6 "reliability and cost controls" and the advisory
review finding on PR #18 that a token-accounting regression must fail CI.
"""

import json
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "eval"))

# The orchestrator imports `anthropic`. The course container has it; if a local
# environment does not, a stub is enough because these tests inject a fake client.
try:
    import anthropic  # noqa: F401
except ImportError:  # pragma: no cover - environment-dependent
    stub = types.ModuleType("anthropic")
    stub.Anthropic = object
    sys.modules["anthropic"] = stub

import orchestrator  # noqa: E402
from run_controls import (  # noqa: E402
    Budget,
    BudgetExceeded,
    ModelCallFailed,
    RunMeter,
    backoff_seconds,
    call_with_retries,
    estimate_cost_usd,
    is_retryable,
)


# --- fakes --------------------------------------------------------------------

class HTTPError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class APITimeoutError(Exception):
    pass


def _usage(inp, out):
    return types.SimpleNamespace(input_tokens=inp, output_tokens=out)


def _final_response(inp=100, out=20):
    text = ('Done.\n```json\n{"handoff": "next", "output_document": '
            '{"summary": "ok", "citation_list": [], '
            '"test_results": [{"requirement": "r1", "result": "pass"}]}, "review_items": []}\n```')
    return types.SimpleNamespace(
        usage=_usage(inp, out),
        content=[types.SimpleNamespace(type="text", text=text)],
        stop_reason="end_turn",
    )


def _tool_response(inp=50, out=10):
    block = types.SimpleNamespace(type="tool_use", name="retrieve", input={"query": "csv export"}, id="t1")
    return types.SimpleNamespace(usage=_usage(inp, out), content=[block], stop_reason="tool_use")


class FakeClient:
    """messages.create returns (or raises) the scripted items in order; then repeats `default`."""

    def __init__(self, script=None, default=None):
        self.script = list(script or [])
        self.default = default
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        item = self.script.pop(0) if self.script else self.default
        if item is None:
            # PR #26 review: an exhausted script must fail the test clearly, not hand the
            # orchestrator a None that breaks somewhere deep inside it.
            raise AssertionError(f"FakeClient script exhausted after {self.calls - 1} call(s) and no default set")
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


# --- token accounting and budgets ----------------------------------------------

def test_record_usage_accumulates_tokens_and_calls():
    meter = RunMeter(Budget())
    meter.record_usage(_usage(100, 20))
    meter.record_usage({"input_tokens": 30, "output_tokens": 5})
    assert (meter.input_tokens, meter.output_tokens, meter.total_tokens, meter.calls) == (130, 25, 155, 2)


def test_cost_estimate_uses_configured_prices():
    budget = Budget(price_input_per_mtok=3.0, price_output_per_mtok=15.0)
    assert estimate_cost_usd(1_000_000, 0, budget) == 3.0
    assert estimate_cost_usd(0, 1_000_000, budget) == 15.0
    assert estimate_cost_usd(10_000, 2_000, budget) == pytest.approx(0.06)


def test_token_budget_stops_before_the_next_call():
    meter = RunMeter(Budget(max_run_tokens=150))
    meter.record_usage(_usage(100, 60))
    with pytest.raises(BudgetExceeded, match="token budget"):
        meter.check("planner")
    assert meter.events[-1]["event"] == "budget_exceeded"


def test_time_budget_stops_the_run():
    clock = FakeClock()
    meter = RunMeter(Budget(max_run_seconds=10), clock=clock)
    meter.check()  # fine at t=0
    clock.now = 11
    with pytest.raises(BudgetExceeded, match="time budget"):
        meter.check()


def test_cost_budget_stops_the_run():
    meter = RunMeter(Budget(max_run_tokens=10**9, max_run_cost_usd=0.01))
    meter.record_usage(_usage(5_000, 0))  # $0.015 at $3/Mtok
    with pytest.raises(BudgetExceeded, match="cost budget"):
        meter.check()


def test_budget_values_can_be_set_from_the_environment(monkeypatch):
    monkeypatch.setenv("MAX_RUN_TOKENS", "1234")
    monkeypatch.setenv("MAX_RETRIES", "1")
    monkeypatch.setenv("CALL_TIMEOUT_SECONDS", "not-a-number")  # ignored, default kept
    b = Budget.from_env()
    assert (b.max_run_tokens, b.max_retries, b.call_timeout_seconds) == (1234, 1, 120.0)


# --- retries -------------------------------------------------------------------

@pytest.mark.parametrize("status", [408, 429, 500, 503, 529])
def test_transient_http_errors_are_retryable(status):
    assert is_retryable(HTTPError(status))


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 422])
def test_client_billing_and_auth_errors_are_not_retryable(status):
    assert not is_retryable(HTTPError(status))


def test_timeouts_and_connection_errors_are_retryable_by_type():
    assert is_retryable(APITimeoutError())
    assert is_retryable(type("APIConnectionError", (Exception,), {})())
    assert not is_retryable(ValueError("bad input"))


def test_backoff_is_exponential_and_capped():
    b = Budget(backoff_base_seconds=2, backoff_max_seconds=10)
    assert [backoff_seconds(n, b) for n in (1, 2, 3, 4)] == [2, 4, 8, 10]


def test_transient_failure_is_retried_then_succeeds():
    meter, waits = RunMeter(Budget(max_retries=3)), []
    attempts = iter([HTTPError(429), APITimeoutError(), "ok"])

    def call():
        item = next(attempts)
        if isinstance(item, Exception):
            raise item
        return item

    assert call_with_retries(call, meter, "planner", sleep=waits.append) == "ok"
    assert meter.retries == 2 and waits == [2.0, 4.0]
    assert [e["event"] for e in meter.events] == ["model_call_retry", "model_call_retry"]


def test_billing_error_fails_fast_without_retrying():
    """The PR #18 case: HTTP 402 is not transient, so it is not retried."""
    meter, waits = RunMeter(Budget(max_retries=3)), []

    def call():
        raise HTTPError(402)

    with pytest.raises(ModelCallFailed, match="not retryable"):
        call_with_retries(call, meter, "reviewer", sleep=waits.append)
    assert meter.retries == 0 and waits == []
    assert meter.events[-1] == {"event": "model_call_failed", "role": "reviewer", "error": "HTTPError (HTTP 402)", "retried": 0}


def test_retries_are_capped():
    meter, waits = RunMeter(Budget(max_retries=2)), []

    def call():
        raise HTTPError(503)

    with pytest.raises(ModelCallFailed, match="retries exhausted"):
        call_with_retries(call, meter, sleep=waits.append)
    assert meter.retries == 2 and len(waits) == 2


# --- wired into the orchestrator -------------------------------------------------

@pytest.fixture(autouse=True)
def _approval_log_in_tmp(tmp_path, monkeypatch):
    # Human checkpoints (eval/human_approval.py) write a log line; keep it out of the
    # repo (CI mounts the workspace read-only) and use the default mode (off -> skipped).
    monkeypatch.setenv("HUMAN_APPROVAL_LOG", str(tmp_path / "human-approvals.jsonl"))
    monkeypatch.delenv("HUMAN_APPROVAL_MODE", raising=False)


def test_human_wait_is_excluded_from_the_time_budget_but_agent_time_is_not():
    now = [0.0]
    meter = RunMeter(Budget(max_run_seconds=600), clock=lambda: now[0])
    now[0] = 100.0                      # agents ran 100 s
    with meter.human_wait():
        now[0] = 1800.0                 # a person reviewed for 1700 s
    assert meter.elapsed == pytest.approx(100.0)
    meter.check("implementer")          # still within budget
    now[0] = 2400.0                     # agents ran another 600 s
    with pytest.raises(BudgetExceeded, match="time budget"):
        meter.check("tester")
    assert meter.summary()["human_wait_seconds"] == pytest.approx(1700.0)


def _run(tmp_path, client, budget=None, path=("planner", "tester")):
    out = tmp_path / "RUN-test.json"
    transcript = orchestrator.run_orchestrator(
        task="Export tasks to CSV.", expected_path=list(path), project_id="proj-csv",
        out_path=str(out), canary=None, client=client, budget=budget or Budget(),
    )
    return transcript, json.loads(out.read_text(encoding="utf-8"))


def test_orchestrator_records_real_token_totals(tmp_path):
    """Guard for the Module 3 bug: token_cost was always 0. It must equal the usage reported."""
    transcript, written = _run(tmp_path, FakeClient(default=_final_response(100, 20)))
    assert written == transcript
    assert written["status"] == "completed" and written["stop_reason"] is None
    assert written["token_cost"] == 240 > 0  # 2 roles x (100 + 20)
    assert written["usage"]["input_tokens"] == 200 and written["usage"]["output_tokens"] == 40
    assert written["usage"]["model_calls"] == 2
    assert written["usage"]["estimated_cost_usd"] == pytest.approx(estimate_cost_usd(200, 40, Budget()))
    roles = [e for e in written["events"] if e["type"] == "subagent"]
    assert [r["usage"]["input_tokens"] + r["usage"]["output_tokens"] for r in roles] == [120, 120]
    assert written["budgets"]["max_run_tokens"] == Budget().max_run_tokens


def test_budget_exceeded_stops_the_run_and_escalates(tmp_path):
    client = FakeClient(default=_final_response(100, 20))
    transcript, written = _run(tmp_path, client, Budget(max_run_tokens=100), path=("planner", "implementer", "tester"))
    assert written["status"] == "stopped" and "token budget" in written["stop_reason"]
    assert written["escalated_to_human"] is True
    assert client.calls == 1  # the second role never called the model
    assert [e["role"] for e in written["events"] if e["type"] == "subagent"] == ["planner"]
    assert written["run_control_events"][-1]["event"] == "run_stopped"


def test_billing_error_stops_the_run_without_retrying(tmp_path):
    client = FakeClient(script=[HTTPError(402)], default=_final_response())
    _, written = _run(tmp_path, client)
    assert written["status"] == "stopped" and "HTTP 402" in written["stop_reason"]
    assert client.calls == 1 and written["usage"]["retries"] == 0
    assert written["escalated_to_human"] is True


def test_transient_error_is_retried_inside_a_run(tmp_path, monkeypatch):
    monkeypatch.setattr("run_controls.time.sleep", lambda s: None)
    client = FakeClient(script=[HTTPError(503)], default=_final_response())
    _, written = _run(tmp_path, client)
    assert written["status"] == "completed" and written["usage"]["retries"] == 1
    assert client.calls == 3  # 1 failed + 1 retry for planner, 1 for tester


def test_iteration_cap_is_enforced_and_recorded(tmp_path):
    client = FakeClient(default=_tool_response())  # never finishes on its own
    _, written = _run(tmp_path, client, Budget(max_role_iterations=3), path=("planner",))
    planner = [e for e in written["events"] if e["type"] == "subagent"][0]
    assert planner["usage"]["iteration_cap_hit"] is True and planner["usage"]["iterations"] == 3
    assert client.calls == 3
    assert {"event": "iteration_cap_hit", "role": "planner", "iterations": 3} in written["run_control_events"]
