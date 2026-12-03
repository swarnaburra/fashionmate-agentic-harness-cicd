#!/usr/bin/env python3
"""Record or check a human checkpoint decision (deterministic; no model call).

Record (the human runs this after reading the plan or the ticket update):
    python scripts/record_approval.py record --checkpoint plan_approval \
        --run-id RUN-20261203-120000 --decision approved --approver engineering-lead \
        --note "plan matches the PRD"

Check (a script or the orchestrator harness asks before continuing; exit 0 only
when the latest decision for that run and checkpoint is "approved"):
    python scripts/record_approval.py check --checkpoint ticket_update --run-id RUN-...

The log is HUMAN_APPROVAL_LOG (default logs/human-approvals.jsonl, git-ignored).
Format and rules: eval/human_approval.py and docs/audit-log-template.md section 6.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "eval"))
import human_approval  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="append one decision")
    rec.add_argument("--checkpoint", required=True, choices=human_approval.CHECKPOINTS)
    rec.add_argument("--run-id", required=True)
    rec.add_argument("--decision", required=True, choices=("approved", "rejected", "changed"))
    rec.add_argument("--approver", required=True, help="role label, e.g. engineering-lead (no personal names)")
    rec.add_argument("--note", default="")

    chk = sub.add_parser("check", help="exit 0 only if the latest decision is approved")
    chk.add_argument("--checkpoint", required=True, choices=human_approval.CHECKPOINTS)
    chk.add_argument("--run-id", required=True)

    args = parser.parse_args(argv)
    if args.command == "record":
        try:
            entry = human_approval.record(args.checkpoint, args.run_id, args.decision, args.approver, args.note)
        except ValueError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(entry))
        return 0

    entry = human_approval.latest(args.run_id, args.checkpoint)
    if entry is None:
        print(f"no decision recorded for {args.checkpoint} on {args.run_id}: not approved")
        return 1
    print(json.dumps(entry))
    return 0 if entry["decision"] == "approved" else 1


if __name__ == "__main__":
    raise SystemExit(main())
