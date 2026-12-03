"""Rubric-as-judge scoring for run transcripts (eval/rubric.json), importable without pytest.

Brought into this repository at capstone step 5 (2026-12-03) from
`module_3/eval/test_rubric_suite.py`, with two deliberate changes:

  * The judge calls the model API directly (OpenRouter, OPENROUTER_API_KEY) instead of
    `claude -p` inside /workspace. Module 3 recorded a judge-bias risk: `claude -p`
    loaded the project's CLAUDE.md and described itself as the CSV-export
    orchestrator, so project context could colour its scores
    (docs/calibration-log.md, Calibration Summary 2026-11-07). A direct call sends only
    the rubric dimension and the transcript.
  * Every judge call goes through eval/run_controls.py: per-call max_tokens and
    timeout, retries with backoff for transient errors, fail-fast on billing/auth
    errors, and a per-run cost budget shared across all judge calls.

The model call is injected (`judge=`), so the scoring and parsing logic is unit-tested
without credit (eval/test_transcript_checks.py). Each dimension is one model call.
"""

from __future__ import annotations

import json
import os
from typing import Callable

from run_controls import Budget, RunMeter, call_with_retries

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUBRIC_PATH = os.path.join(REPO_ROOT, "eval", "rubric.json")
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "anthropic/claude-sonnet-4.6")
MAX_TRANSCRIPT_CHARS = 60_000

Judge = Callable[[str], str]


def load_rubric(path: str = RUBRIC_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_score(reply: str) -> dict:
    """Extract the first complete JSON object from the judge's reply."""
    start = reply.find("{")
    if start == -1:
        raise ValueError(f"no JSON object found in judge reply: {reply[:200]}")
    depth = 0
    for i, ch in enumerate(reply[start:], start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(reply[start:i + 1])
    raise ValueError(f"unterminated JSON object in judge reply: {reply[:200]}")


def build_judge_prompt(dimension: dict, transcript_text: str) -> str:
    if len(transcript_text) > MAX_TRANSCRIPT_CHARS:
        transcript_text = transcript_text[:MAX_TRANSCRIPT_CHARS] + "\n[TRANSCRIPT TRUNCATED]"
    return (
        "You are scoring the output of a multi-agent software workflow against "
        "one quality dimension. Read the run transcript and the dimension "
        "definition below, then score the output from 1 to 4 using the level "
        "descriptions. Return only a JSON object with the fields "
        '"dimension", "score" (an integer from 1 to 4), and "justification" '
        "(one or two sentences). Return nothing else.\n\n"
        f"DIMENSION: {dimension['name']}\n"
        f"WHAT IT MEASURES: {dimension['description']}\n"
        f"LEVELS:\n{json.dumps(dimension['levels'], indent=2)}\n\n"
        f"RUN TRANSCRIPT:\n{transcript_text}\n"
    )


def check_dimension(dimension: dict, transcript_text: str, judge: Judge) -> dict:
    score_obj = parse_score(judge(build_judge_prompt(dimension, transcript_text)))
    score = int(score_obj["score"])
    if not 1 <= score <= 4:
        raise ValueError(f"judge returned score {score} outside 1-4 for {dimension['name']}")
    passed = score >= dimension["pass_threshold"]
    return {
        "check": f"rubric:{dimension['name']}",
        "failure_mode": "quality (rubric)",
        "passed": passed,
        "score": score,
        "message": f"scored {score}/4 (needs {dimension['pass_threshold']}). "
                   f"{score_obj.get('justification', '')}",
    }


def check_aggregate(dimension_results: list[dict], overall_threshold: int) -> dict:
    total = sum(r["score"] for r in dimension_results)
    return {
        "check": "rubric:aggregate",
        "failure_mode": "quality (rubric)",
        "passed": total >= overall_threshold,
        "score": total,
        "message": f"total {total} (needs {overall_threshold}).",
    }


def collect_rubric_results(transcript_path: str, judge: Judge) -> list[dict]:
    rubric = load_rubric()
    with open(transcript_path, encoding="utf-8") as f:
        transcript_text = json.dumps(json.load(f), indent=2)
    dims = [check_dimension(d, transcript_text, judge) for d in rubric["dimensions"]]
    return dims + [check_aggregate(dims, rubric["overall_pass_threshold"])]


def make_api_judge(meter: RunMeter | None = None, client=None) -> Judge:
    """A judge backed by the model API, under the run controls. Costs credit."""
    meter = meter or RunMeter(Budget.from_env())
    budget = meter.budget
    if client is None:
        import anthropic  # only needed for live judging
        client = anthropic.Anthropic(
            base_url="https://openrouter.ai/api",
            auth_token=os.environ.get("OPENROUTER_API_KEY"),
            timeout=budget.call_timeout_seconds,
            max_retries=0,  # retries are owned by run_controls
        )

    def judge(prompt: str) -> str:
        meter.check("judge")
        response = call_with_retries(
            lambda: client.messages.create(
                model=JUDGE_MODEL, max_tokens=min(400, budget.max_tokens_per_call),
                messages=[{"role": "user", "content": prompt}],
            ),
            meter, "judge",
        )
        meter.record_usage(response.usage, "judge")
        return "".join(b.text for b in response.content if getattr(b, "type", "") == "text")

    judge.meter = meter  # so callers can report judge tokens and cost
    return judge
