"""Score a directory of holdout transcripts: deterministic checks, then the rubric.

Run from anywhere:
    python3 eval/run_holdout.py .eval-artifacts/runs/holdout --deterministic-only   # free
    python3 eval/run_holdout.py .eval-artifacts/runs/holdout --out report.json      # rubric costs credit

Until capstone step 5 (2026-12-03) this script crashed on import in this repository: it
imported `collect_results` and `collect_rubric_results` from test files that, in this
repo, are different files (CI smoke tests). The checks now live in
eval/transcript_checks.py and the judge in eval/rubric_judge.py.

Gate (unchanged from Module 3): a task that fails any deterministic check gets no rubric
score, because a rubric score on a malformed run is not meaningful.

Expected-task coverage: tasks listed in docs/holdout-task-set.md that have no transcript
(HO-07 crashed in Module 3) are reported as missing, not silently left out.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from transcript_checks import REPO_ROOT, collect_results  # noqa: E402

TASK_SET_PATH = os.path.join(REPO_ROOT, "docs", "holdout-task-set.md")


def expected_task_ids(path: str = TASK_SET_PATH) -> list[str]:
    with open(path, encoding="utf-8") as f:
        return sorted(set(re.findall(r"^## (HO-\d+)\s*$", f.read(), flags=re.MULTILINE)))


def run_holdout(holdout_dir: str, judge=None) -> dict:
    """Score every transcript; judge=None means deterministic only (no credit)."""
    transcripts = sorted(
        os.path.join(holdout_dir, f) for f in os.listdir(holdout_dir) if f.endswith(".json")
    )
    measured = [os.path.splitext(os.path.basename(p))[0] for p in transcripts]
    missing = [t for t in expected_task_ids() if t not in measured]

    tasks, failing_checks = [], {}
    det_passed = det_total = rubric_score = rubric_max = dims_passed = dims_total = fully = 0
    for path in transcripts:
        task_id = os.path.splitext(os.path.basename(path))[0]
        det = collect_results(path)
        ok = sum(r["passed"] for r in det)
        det_passed += ok
        det_total += len(det)
        for r in det:
            if not r["passed"]:
                failing_checks[r["check"]] = failing_checks.get(r["check"], 0) + 1
        task = {"task": task_id, "deterministic": f"{ok}/{len(det)}",
                "failed_checks": [r["check"] for r in det if not r["passed"]], "rubric": None}
        if ok == len(det) and judge is not None:
            from rubric_judge import collect_rubric_results
            rub = collect_rubric_results(path, judge)
            dims = [r for r in rub if r["check"] != "rubric:aggregate"]
            aggregate = next(r for r in rub if r["check"] == "rubric:aggregate")
            rubric_score += aggregate["score"]
            rubric_max += 4 * len(dims)
            dims_passed += sum(r["passed"] for r in dims)
            dims_total += len(dims)
            fully += int(aggregate["passed"])
            task["rubric"] = {r["check"]: r.get("score") for r in rub}
        tasks.append(task)

    return {
        "holdout_dir": holdout_dir,
        "tasks_expected": len(measured) + len(missing),
        "tasks_measured": len(measured),
        "tasks_missing": missing,
        "deterministic": {"passed": det_passed, "total": det_total},
        "failing_checks": failing_checks,
        "rubric": None if judge is None else {
            "score": rubric_score, "max": rubric_max,
            "dimensions_passed": dims_passed, "dimensions_total": dims_total,
            "tasks_passing_both_layers": fully,
        },
        "tasks": tasks,
    }


def print_report(report: dict) -> None:
    print(f"Holdout set size: {report['tasks_expected']} tasks "
          f"({report['tasks_measured']} with transcripts"
          + (f"; missing: {', '.join(report['tasks_missing'])}" if report["tasks_missing"] else "") + ")")
    d = report["deterministic"]
    print(f"Deterministic checks: {d['passed']} / {d['total']} passing across measured tasks")
    for name, count in sorted(report["failing_checks"].items()):
        print(f" - {name}: failed on {count} task(s)")
    r = report["rubric"]
    if r is None:
        print("Rubric suite: not run (--deterministic-only)")
    else:
        print(f"Rubric suite: {r['score']} / {r['max']} aggregate, "
              f"{r['dimensions_passed']} / {r['dimensions_total']} dimension checks passing threshold")
        print(f"Tasks passing both layers fully: {r['tasks_passing_both_layers']} / {report['tasks_expected']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score a holdout transcript directory.")
    parser.add_argument("holdout_dir")
    parser.add_argument("--deterministic-only", action="store_true",
                        help="skip the rubric judge (no model calls, no credit)")
    parser.add_argument("--out", help="also write the report as JSON")
    args = parser.parse_args(argv)

    judge = None
    if not args.deterministic_only:
        from rubric_judge import make_api_judge
        judge = make_api_judge()
    report = run_holdout(args.holdout_dir, judge)
    if judge is not None:
        report["judge_usage"] = judge.meter.summary()
    print_report(report)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
