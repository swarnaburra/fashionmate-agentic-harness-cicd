"""Human checkpoint gate and approval log (capstone step 4b).

The two human checkpoints in CLAUDE.md ("Human-in-the-loop checkpoints") were
enforced only by the orchestrator's instructions and left no record
(docs/audit-log-template.md section 6; advisory review, PR #21). This module makes
them a deterministic gate with an audit line:

  * plan_approval  - after the planner, before any implementer step
  * ticket_update  - before the project manager touches the shared ticket

Every decision is one JSON line in HUMAN_APPROVAL_LOG (default
logs/human-approvals.jsonl), in the format the audit template specifies:

  {"timestamp", "event": "human_approval", "checkpoint", "run_id", "decision",
   "approver", "note"}

Only "approved" lets the run continue. "rejected" and "changed" stop the run and
hand it back to the human (status "stopped", escalated_to_human true). "skipped"
is written when a run is started with approvals turned off (scripted and CI runs),
so a transcript can never look as if a person approved something they never saw; the
transcript also carries human_approvals_skipped: true. A "skipped" line is never
accepted as a human decision (independent review of PR #22: in file mode a reused
run id let an earlier "skipped" line pass the gate).

Modes (HUMAN_APPROVAL_MODE):
  off          default for scripted runs; records "skipped"
  interactive  asks the person at the terminal
  file         writes the plan to logs/pending-approval-<run>-<checkpoint>.md, prints
               the record command, and waits (HUMAN_APPROVAL_TIMEOUT_SECONDS, default
               900) for a decision recorded AFTER the gate opened; no decision in time
               means rejected

`approver` is a role label (e.g. engineering-lead), never a personal name: the logs
are evidence that may be shared, and the policy forbids PII in them.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import time
from pathlib import Path
from typing import Callable

CHECKPOINTS = ("plan_approval", "ticket_update")
DECISIONS = ("approved", "rejected", "changed", "skipped")
APPROVER_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
MAX_NOTE_CHARS = 500

# A decider gets (checkpoint, run_id, summary) and returns (decision, approver, note).
Decider = Callable[[str, str, str], tuple[str, str, str]]


def log_path() -> Path:
    return Path(os.environ.get("HUMAN_APPROVAL_LOG", "logs/human-approvals.jsonl"))


def checkpoint_before(role: str, previous_roles: list[str]) -> str | None:
    """Which checkpoint (if any) must pass before `role` runs."""
    name = role.replace("-", "_")
    if name.startswith("project_manager"):
        return "ticket_update"
    if name.startswith("implementer") and any(r.startswith("planner") for r in previous_roles):
        return "plan_approval"
    return None


def validate(checkpoint: str, run_id: str, decision: str, approver: str, note: str) -> None:
    if checkpoint not in CHECKPOINTS:
        raise ValueError(f"checkpoint must be one of {list(CHECKPOINTS)}")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {list(DECISIONS)}")
    if not APPROVER_PATTERN.match(approver or ""):
        raise ValueError("approver must be a role label such as engineering-lead, not a personal name")
    if len(note or "") > MAX_NOTE_CHARS:
        raise ValueError(f"note is longer than {MAX_NOTE_CHARS} characters")


def record(checkpoint: str, run_id: str, decision: str, approver: str, note: str = "",
           path: Path | None = None) -> dict:
    """Validate and append one approval line. Returns the record."""
    validate(checkpoint, run_id, decision, approver, note)
    entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "event": "human_approval",
        "checkpoint": checkpoint,
        "run_id": run_id,
        "decision": decision,
        "approver": approver,
        "note": note or "",
    }
    target = path or log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def is_human_decision(entry: dict) -> bool:
    return entry.get("decision") in ("approved", "rejected", "changed") and entry.get("approver") != "no-human"


def latest(run_id: str, checkpoint: str, path: Path | None = None, *,
           human_only: bool = False, since: str | None = None) -> dict | None:
    """Most recent decision for this run and checkpoint, or None.

    human_only skips harness-written lines ("skipped", "no-human"); since (an ISO UTC
    timestamp) skips decisions recorded before that moment."""
    target = path or log_path()
    if not target.exists():
        return None
    found = None
    for line in target.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("run_id") != run_id or entry.get("checkpoint") != checkpoint:
            continue
        if human_only and not is_human_decision(entry):
            continue
        if since and entry.get("timestamp", "") < since:
            continue
        found = entry
    return found


def skip_decider(checkpoint: str, run_id: str, summary: str) -> tuple[str, str, str]:
    """Approvals off: continue, but record honestly that no person decided."""
    return "skipped", "no-human", "approvals disabled for this run (HUMAN_APPROVAL_MODE=off)"


def interactive_decider(checkpoint: str, run_id: str, summary: str,
                        ask: Callable[[str], str] = input) -> tuple[str, str, str]:
    """Ask the person at the terminal. Anything other than y/yes is a rejection."""
    print(f"\n=== Human checkpoint: {checkpoint} (run {run_id}) ===")
    print(summary[:2000] if summary else "(no summary)")
    answer = ask("Approve? [y/N]: ").strip().lower()
    approver = ask("Your role label (e.g. engineering-lead): ").strip().lower() or "engineering-lead"
    note = ask("Note (optional): ").strip()
    return ("approved" if answer in ("y", "yes") else "rejected"), approver, note


def file_decider(checkpoint: str, run_id: str, summary: str, *, sleep=None, clock=None,
                 timeout: float | None = None, poll_seconds: float = 5.0) -> tuple[str, str, str]:
    """Wait for a person to record a decision with scripts/record_approval.py.

    The plan (or run summary) is written next to the log so the person can read it, and
    only a human decision recorded after this gate opened counts. No decision before the
    timeout is a rejection."""
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    if timeout is None:
        timeout = float(os.environ.get("HUMAN_APPROVAL_TIMEOUT_SECONDS", "900"))
    opened = datetime.datetime.now(datetime.timezone.utc).isoformat()
    pending = log_path().parent / f"pending-approval-{run_id}-{checkpoint}.md"
    pending.parent.mkdir(parents=True, exist_ok=True)
    command = (f"python scripts/record_approval.py record --checkpoint {checkpoint} --run-id {run_id} "
               f"--decision approved|rejected|changed --approver <role label>")
    pending.write_text(f"# {checkpoint} for {run_id}\n\n{summary or '(no summary)'}\n\nRecord with:\n\n    {command}\n",
                       encoding="utf-8")
    print(f"\n=== Waiting for {checkpoint} on {run_id} (up to {int(timeout)}s) ===\nRead {pending}\nThen run: {command}",
          flush=True)
    deadline = clock() + timeout
    while True:
        entry = latest(run_id, checkpoint, human_only=True, since=opened)
        if entry is not None:
            return entry["decision"], entry["approver"], f"recorded at {entry['timestamp']}"
        if clock() >= deadline:
            return "rejected", "no-human", f"no human decision within {int(timeout)}s"
        sleep(poll_seconds)


def approval_mode() -> str:
    mode = os.environ.get("HUMAN_APPROVAL_MODE", "off").lower()
    return mode if mode in ("interactive", "file") else "off"


def decider_from_env() -> Decider:
    mode = approval_mode()
    if mode == "interactive":
        return interactive_decider
    if mode == "file":
        return file_decider
    return skip_decider


def gate(checkpoint: str, run_id: str, summary: str, decider: Decider) -> dict:
    """Ask, record, and return the record. The caller continues only if allowed(record).

    Bad input (an approver that is a personal name, a closed terminal) is recorded as a
    rejection instead of crashing the run without a transcript."""
    try:
        decision, approver, note = decider(checkpoint, run_id, summary)
        return record(checkpoint, run_id, decision, approver, note)
    except (ValueError, EOFError) as exc:
        return record(checkpoint, run_id, "rejected", "no-human", f"invalid checkpoint input: {exc}"[:MAX_NOTE_CHARS])


def allowed(entry: dict) -> bool:
    return entry["decision"] in ("approved", "skipped")
