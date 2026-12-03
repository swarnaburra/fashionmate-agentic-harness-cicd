"""Tests for scripts/run-reviewer.py status reporting (no network, no model call).

The advisory review always exits 0, so whether a review actually happened must be
recorded in review-audit.json (review_performed / review_error). Added after PR #18,
where an HTTP 402 produced no review while the job and the audit summary said success.
"""

import importlib.util
import io
import json
import urllib.error
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("run_reviewer", REPO / "scripts" / "run-reviewer.py")
reviewer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reviewer)


class _Response:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _http_error(code):
    return urllib.error.HTTPError("https://openrouter.ai/api/v1/messages", code, "error", {}, io.BytesIO(b'{"error":"x"}'))


def test_missing_key_reports_no_review(monkeypatch):
    monkeypatch.delenv("ADVISORY_REVIEW_API_KEY", raising=False)
    text, error = reviewer.call_anthropic("review this")
    assert error == "advisory review key not available"
    assert "No review was performed" in text


def test_http_402_reports_no_review(monkeypatch):
    monkeypatch.setenv("ADVISORY_REVIEW_API_KEY", "test-key-not-real")

    def fail(*args, **kwargs):
        raise _http_error(402)

    monkeypatch.setattr(reviewer.urllib.request, "urlopen", fail)
    text, error = reviewer.call_anthropic("review this")
    assert error == "HTTP 402"
    assert "HTTP 402" in text


def test_successful_call_reports_a_review(monkeypatch):
    monkeypatch.setenv("ADVISORY_REVIEW_API_KEY", "test-key-not-real")
    monkeypatch.setattr(
        reviewer.urllib.request, "urlopen",
        lambda *a, **k: _Response({"content": [{"type": "text", "text": "## Advisory Code Review\n\nLooks fine."}]}),
    )
    text, error = reviewer.call_anthropic("review this")
    assert error is None and "Looks fine." in text


def test_audit_records_review_performed_false_on_failure(monkeypatch, tmp_path):
    (tmp_path / "a.md").write_text("# doc\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(reviewer, "OUT_DIR", tmp_path / "out")
    monkeypatch.setenv("CHANGED_FILES", "a.md")
    monkeypatch.setenv("ADVISORY_REVIEW_API_KEY", "test-key-not-real")

    def fail(*args, **kwargs):
        raise _http_error(402)

    monkeypatch.setattr(reviewer.urllib.request, "urlopen", fail)
    assert reviewer.main() == 0  # still advisory: never fails the job
    audit = json.loads((tmp_path / "out" / "review-audit.json").read_text(encoding="utf-8"))
    assert audit["review_performed"] is False and audit["review_error"] == "HTTP 402"
    assert "test-key-not-real" not in json.dumps(audit)  # key value never recorded
