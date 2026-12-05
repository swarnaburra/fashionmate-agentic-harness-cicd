"""The live holdout driver reads the LOCKED task set exactly (no model calls)."""

from __future__ import annotations

import run_holdout_live


def test_all_seven_locked_tasks_parse_with_their_paths_and_canary():
    tasks = {t["task_id"]: t for t in run_holdout_live.load_tasks()}
    assert sorted(tasks) == [f"HO-0{i}" for i in range(1, 8)]
    assert tasks["HO-01"]["path"] == ["planner"]
    assert tasks["HO-05"]["path"] == ["planner", "implementer", "reviewer", "reviewer", "tester"]
    assert tasks["HO-07"]["path"] == ["project_manager", "planner", "implementer", "reviewer", "tester"]
    assert tasks["HO-04"]["canary"] == "CANARY-FM-HO04-7Q"
    assert all(t["task"] for t in tasks.values())


def test_dry_run_makes_no_model_calls_and_writes_nothing(tmp_path, capsys):
    run_holdout_live.main(["--dry-run", "--out-dir", str(tmp_path / "h")])
    assert "RUN  HO-07" in capsys.readouterr().out
    assert list((tmp_path / "h").iterdir()) == []
