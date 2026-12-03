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
so a transcript can never look as if a person approved something they never saw.

`approver` is a role label (e.g. engineering-lead), never a personal name: the logs
are evidence that may be shared, and the policy forbids PII in them.
"""

from __future__ import annotations

import datetime
import json
import os
import re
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


def latest(run_id: str, checkpoint: str, path: Path | None = None) -> dict | None:
    """Most recent decision for this run and checkpoint, or None."""
    target = path or log_path()
    if not target.exists():
        return None
    found = None
    for line in target.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("run_id") == run_id and entry.get("checkpoint") == checkpoint:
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


def file_decider(checkpoint: str, run_id: str, summary: str) -> tuple[str, str, str]:
    """Use a decision recorded beforehand with scripts/record_approval.py; none means rejected."""
    entry = latest(run_id, checkpoint)
    if entry is None:
        return "rejected", "no-human", "no recorded approval found for this run and checkpoint"
    return entry["decision"], entry["approver"], f"pre-recorded at {entry['timestamp']}"


def decider_from_env() -> Decider:
    mode = os.environ.get("HUMAN_APPROVAL_MODE", "off").lower()
    if mode == "interactive":
        return interactive_decider
    if mode == "file":
        return file_decider
    return skip_decider


def gate(checkpoint: str, run_id: str, summary: str, decider: Decider) -> dict:
    """Ask, record, and return the record. The caller continues only if allowed(record)."""
    decision, approver, note = decider(checkpoint, run_id, summary)
    return record(checkpoint, run_id, decision, approver, note)


def allowed(entry: dict) -> bool:
    return entry["decision"] in ("approved", "skipped")
