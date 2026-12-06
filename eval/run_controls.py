"""Reliability and cost controls for eval/orchestrator.py (capstone Workstream 6).

Pure module: no model client, no network. The orchestrator passes its model call
in as a function, so every control here is unit-testable without credit
(eval/test_run_controls.py).

Controls:
  * per-call:     max_tokens (MAX_TOKENS_PER_CALL) and a request timeout
                  (CALL_TIMEOUT_SECONDS), both applied by the orchestrator.
  * per-role:     max model iterations per role (MAX_ROLE_ITERATIONS).
  * per-run:      token budget (MAX_RUN_TOKENS), wall-clock budget
                  (MAX_RUN_SECONDS) and estimated cost budget (MAX_RUN_COST_USD).
  * retries:      transient failures (timeouts, connection errors, 408/409/429/5xx)
                  are retried with exponential backoff (MAX_RETRIES, BACKOFF_*).
                  Non-transient failures (400/401/402/403/404/422...) fail fast:
                  retrying a billing or auth error only burns time.
  * fallback:     when a budget is exceeded or a call fails for good, the run
                  stops (fail closed), the partial transcript is written with
                  status "stopped" and the reason, and the run is handed to a
                  human. Nothing continues on a half-finished handoff.

All limits are read from environment variables so a run can be tightened
without a code change; the values used are written into every transcript.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Budget:
    # 4096 since capstone E2E-06: at 2048 the tester's prose findings used the whole reply and
    # its final JSON block was cut off. Output is billed only as generated, so the cap is a
    # ceiling, not a cost; the per-run cost budget still bounds the run.
    max_tokens_per_call: int = 4096
    call_timeout_seconds: float = 120.0
    max_role_iterations: int = 10
    # 300k since the capstone holdout run: five-role runs measured 143k (E2E-07, completed)
    # and 155k-162k (E2E-06, HO-05, HO-07, each stopped by this budget before finishing).
    # The cost budget stays the money control; at Sonnet prices $1.00 is roughly 300k tokens.
    max_run_tokens: int = 300_000
    max_run_seconds: float = 600.0
    max_run_cost_usd: float = 1.00
    max_retries: int = 3
    backoff_base_seconds: float = 2.0
    backoff_max_seconds: float = 30.0
    # Price assumptions for the cost estimate (USD per million tokens). These are
    # configuration, not measurements: check the model's current price on
    # OpenRouter and set PRICE_INPUT_PER_MTOK / PRICE_OUTPUT_PER_MTOK if it differs.
    price_input_per_mtok: float = 3.0
    price_output_per_mtok: float = 15.0

    @classmethod
    def from_env(cls) -> "Budget":
        d = cls()
        return cls(
            max_tokens_per_call=_env_int("MAX_TOKENS_PER_CALL", d.max_tokens_per_call),
            call_timeout_seconds=_env_float("CALL_TIMEOUT_SECONDS", d.call_timeout_seconds),
            max_role_iterations=_env_int("MAX_ROLE_ITERATIONS", d.max_role_iterations),
            max_run_tokens=_env_int("MAX_RUN_TOKENS", d.max_run_tokens),
            max_run_seconds=_env_float("MAX_RUN_SECONDS", d.max_run_seconds),
            max_run_cost_usd=_env_float("MAX_RUN_COST_USD", d.max_run_cost_usd),
            max_retries=_env_int("MAX_RETRIES", d.max_retries),
            backoff_base_seconds=_env_float("BACKOFF_BASE_SECONDS", d.backoff_base_seconds),
            backoff_max_seconds=_env_float("BACKOFF_MAX_SECONDS", d.backoff_max_seconds),
            price_input_per_mtok=_env_float("PRICE_INPUT_PER_MTOK", d.price_input_per_mtok),
            price_output_per_mtok=_env_float("PRICE_OUTPUT_PER_MTOK", d.price_output_per_mtok),
        )

    def to_dict(self) -> dict:
        return asdict(self)


class BudgetExceeded(RuntimeError):
    """A per-run budget has been reached or exceeded (checks use >=); the run must stop
    before the next model call."""


class ModelCallFailed(RuntimeError):
    """A model call failed for good (non-retryable, or retries exhausted)."""


def estimate_cost_usd(input_tokens: int, output_tokens: int, budget: Budget) -> float:
    return round(
        input_tokens / 1_000_000 * budget.price_input_per_mtok
        + output_tokens / 1_000_000 * budget.price_output_per_mtok,
        6,
    )


@dataclass
class RunMeter:
    """Counts tokens, calls and retries for one run and enforces the run budgets."""

    budget: Budget
    clock: object = time.monotonic
    started: float = field(default=0.0)
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    retries: int = 0
    human_wait_seconds: float = 0.0
    events: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self.started = self.clock()

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def elapsed(self) -> float:
        """Agent run time: wall clock minus time spent waiting on a human checkpoint."""
        return self.clock() - self.started - self.human_wait_seconds

    @contextmanager
    def human_wait(self):
        """Pause the time budget while a person reviews a checkpoint.

        Capstone run E2E-03: the plan approval took ~27 minutes of reading, and the 600 s
        budget (meant to cap agent run time) stopped the run before the implementer's first
        call. A careful review must not spend the agents' budget. Tokens and cost are
        unaffected: no model call happens while the checkpoint is open."""
        paused_at = self.clock()
        try:
            yield
        finally:
            waited = self.clock() - paused_at
            self.human_wait_seconds += waited
            self.events.append({"event": "human_wait", "seconds": round(waited, 1)})

    @property
    def estimated_cost_usd(self) -> float:
        return estimate_cost_usd(self.input_tokens, self.output_tokens, self.budget)

    def record_usage(self, usage, role: str = "") -> tuple[int, int]:
        """Add one response's usage. Accepts an object or dict with input/output tokens."""
        get = usage.get if isinstance(usage, dict) else (lambda k, d=0: getattr(usage, k, d))
        inp = int(get("input_tokens", 0) or 0)
        out = int(get("output_tokens", 0) or 0)
        self.input_tokens += inp
        self.output_tokens += out
        self.calls += 1
        return inp, out

    def check(self, role: str = "") -> None:
        """Raise BudgetExceeded before the next call if any run budget is used up."""
        b = self.budget
        reason = None
        if self.total_tokens >= b.max_run_tokens:
            reason = f"token budget reached: {self.total_tokens} >= {b.max_run_tokens}"
        elif self.elapsed >= b.max_run_seconds:
            reason = f"time budget reached: {self.elapsed:.1f}s >= {b.max_run_seconds}s"
        elif self.estimated_cost_usd >= b.max_run_cost_usd:
            reason = f"cost budget reached: ${self.estimated_cost_usd:.4f} >= ${b.max_run_cost_usd}"
        if reason:
            self.events.append({"event": "budget_exceeded", "role": role, "reason": reason})
            raise BudgetExceeded(reason)

    def summary(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "model_calls": self.calls,
            "retries": self.retries,
            "estimated_cost_usd": self.estimated_cost_usd,
            "human_wait_seconds": round(self.human_wait_seconds, 1),
        }


def is_retryable(exc: BaseException) -> bool:
    """Transient errors are retried; billing, auth and request errors are not."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status in RETRYABLE_STATUS
    name = type(exc).__name__.lower()
    return "timeout" in name or "connection" in name


def backoff_seconds(attempt: int, budget: Budget) -> float:
    """Exponential backoff for retry number `attempt` (1-based), capped."""
    return min(budget.backoff_base_seconds * (2 ** (attempt - 1)), budget.backoff_max_seconds)


def call_with_retries(call, meter: RunMeter, role: str = "", sleep=None):
    """Run `call()` with the retry policy. Returns its result or raises ModelCallFailed."""
    sleep = sleep or time.sleep  # looked up at call time so tests can replace it
    budget = meter.budget
    attempt = 0
    while True:
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 - classified below
            status = getattr(exc, "status_code", None)
            label = f"{type(exc).__name__}" + (f" (HTTP {status})" if status else "")
            if not is_retryable(exc):
                meter.events.append({"event": "model_call_failed", "role": role, "error": label, "retried": attempt})
                raise ModelCallFailed(f"{label}: not retryable") from exc
            if attempt >= budget.max_retries:
                meter.events.append({"event": "model_call_failed", "role": role, "error": label, "retried": attempt})
                raise ModelCallFailed(f"{label}: retries exhausted after {attempt}") from exc
            attempt += 1
            meter.retries += 1
            wait = backoff_seconds(attempt, budget)
            meter.events.append({"event": "model_call_retry", "role": role, "error": label, "attempt": attempt, "wait_seconds": wait})
            sleep(wait)
