"""Run the locked holdout set live (costs credit), then score it with eval/run_holdout.py.

    python3 eval/run_holdout_live.py --out-dir .eval-artifacts/runs/holdout-capstone

Tasks, paths and canaries are read from docs/holdout-task-set.md (LOCKED; this script
never edits it). Conditions match the Module 3 holdout run so the result is comparable
with the recorded baseline (83/84 deterministic, HO-07 missing):

  - project id "glamup" and the simulated retrieval backend (`--retrieval sim`), as in
    Module 3. The real retrieval corpus (.memory/reference) holds only the CSV-export
    documents, so FashionMate questions would measure a corpus gap, not the harness.
  - Human checkpoints off (HUMAN_APPROVAL_MODE=off): an unattended evaluation run. Every
    transcript records `human_approvals_skipped: true`; nothing reads as human-approved.

Each task runs under its own cost cap (MAX_RUN_COST_USD, default here $0.80). A task whose
transcript already exists is skipped, so an interrupted run can be resumed without paying
twice. The run order and outcome of each task are printed and written next to the directory as <dir>-run-log.json (not inside it, where the
scorer would read it as a transcript).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TASK_SET = Path(__file__).resolve().parents[1] / "docs" / "holdout-task-set.md"


def load_tasks(path: Path = TASK_SET) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    tasks = []
    for block in re.split(r"^## (?=HO-\d+\s*$)", text, flags=re.MULTILINE)[1:]:
        task_id = block.split("\n", 1)[0].strip()
        desc = re.search(r'\*\*Task description:\*\*\s*"(.*?)"\s*$', block, re.MULTILINE)
        run_with = re.search(r"\*\*Run with:\*\*\s*`([^`]*)`", block)
        if not (desc and run_with):
            raise ValueError(f"{task_id}: missing task description or run-with line")
        argv = shlex.split(run_with.group(1))
        path_roles, canary, i = [], None, 0
        while i < len(argv):
            if argv[i] == "--path":
                i += 1
                while i < len(argv) and not argv[i].startswith("--"):
                    path_roles.append(argv[i])
                    i += 1
            elif argv[i] == "--canary":
                canary = argv[i + 1]
                i += 2
            else:
                i += 1
        tasks.append({"task_id": task_id, "task": desc.group(1), "path": path_roles, "canary": canary})
    return tasks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out-dir", default=".eval-artifacts/runs/holdout-capstone")
    parser.add_argument("--project", default="glamup")
    parser.add_argument("--retrieval", default="sim", choices=("sim", "real"))
    parser.add_argument("--only", nargs="*", help="run only these task ids, e.g. HO-01 HO-07")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, make no model calls")
    args = parser.parse_args(argv)

    os.environ.setdefault("HUMAN_APPROVAL_MODE", "off")
    os.environ.setdefault("MAX_RUN_COST_USD", "0.80")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks = [t for t in load_tasks() if not args.only or t["task_id"] in args.only]
    log = []
    for t in tasks:
        out = out_dir / f"{t['task_id']}.json"
        line = f"{t['task_id']}: path={t['path']} canary={t['canary']}"
        if out.exists():
            print(f"SKIP {line} (transcript exists)", flush=True)
            log.append({**t, "outcome": "skipped-existing"})
            continue
        print(f"RUN  {line}", flush=True)
        if args.dry_run:
            continue
        import orchestrator  # imported late so --dry-run needs no API client
        transcript = orchestrator.run_orchestrator(
            task=t["task"], expected_path=t["path"], project_id=args.project,
            out_path=str(out), canary=t["canary"], retrieval_backend=args.retrieval,
        )
        log.append({**t, "outcome": transcript["status"], "stop_reason": transcript.get("stop_reason"),
                    "usage": transcript["usage"]})
    if not args.dry_run:
        (out_dir.parent / f"{out_dir.name}-run-log.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
        spent = sum((e.get("usage") or {}).get("estimated_cost_usd", 0) for e in log)
        print(f"\nTasks run: {sum(e['outcome'] != 'skipped-existing' for e in log)}  "
              f"Estimated cost: ${spent:.4f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
