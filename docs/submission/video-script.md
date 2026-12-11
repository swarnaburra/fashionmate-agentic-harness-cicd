# Video Script (target 8 to 9 minutes)

Author: Swarna Burra. Presenter: Swarna Burra. Record with the slide deck plus screen captures of the repository, a terminal (PowerShell) and the container. No live model calls are needed: every live result is a committed transcript, and the governance demo is a test that costs nothing.

**Before recording**

- Docker Desktop running; image `agentic_engineer_4` built.
- Close anything showing your OpenRouter key, email or other private windows. Never type or show the key.
- Open: the deck (Present mode), the GitHub repo page, VS Code on the repo, one PowerShell window in the repo folder.
- Font size up in VS Code and the terminal (Ctrl + plus) so text is readable in the recording.
- Record at 1920×1080. Windows: Xbox Game Bar (Win + G) or OBS; upload to YouTube as **Unlisted** or Google Drive with "Anyone with the link can view", then test the link in a private browser window.

| # | Time | Show | Say (in your own words) |
|---|---|---|---|
| 1 | 0:00 to 1:00 | Slides 1 and 2 | Who you are; the workflow (a FashionMate feature ticket from plan to Done); the stakeholder (an engineering lead on a small team); the baseline problem (first multi-agent run worked on the wrong task, approved its own work, 6/16); the expected value. **The brief requires these in the first minute.** |
| 2 | 1:00 to 1:40 | GitHub repo page, then `README.md` | The repo structure (README "Repository map"), the fork path: clone, `docker build`, `pytest eval/` with no key, measured at 14.6 minutes. |
| 3 | 1:40 to 2:40 | Slides 3, 4 and 5 | The workflow: five scoped agents, two gates in code, two human checkpoints, loop-back and halt. The four enforcement layers and MCP storage and retrieval. Slide 5: the Module 1 and 2 foundations (sandbox, PRD, rubric and thresholds, baseline, iteration log, versioned agents and skills, memory layout, reflection log). Optionally open `docs/reflection-log.md` for 5 seconds. |
| 4 | 2:40 to 3:40 | Terminal: start the container and run the tests (commands below); then VS Code: open `.eval-artifacts/runs/capstone/E2E-07.json` | "Containerized harness": the container starts and 261 tests pass. Then the end-to-end run (say: "this is the committed transcript of a live run; re-running it costs about 60 cents"): scroll the transcript to show the `human_approval` events (plan_approval, ticket_update, approver `engineering-lead`), the single implementer `write_entry` (decision), the `gate` events passing, the tester's 29 `test_results`, and the project manager's "Done". Then slide 6 for the numbers. |
| 5 | 3:40 to 5:00 | Slide 7, then VS Code: `E2E-01.json` / `E2E-01.log`, then terminal: the denial test | **Governance stopping an over-reaching agent.** In E2E-01 the implementer wrote review, test-report and ticket-status entries: in `E2E-01.json` search (Ctrl+F) for `All four CSV-EXPORT-1 artefacts` to show its own handoff saying it wrote "decision, review, test-report, ticket-status", then show the four `write_entry` lines by `implementer` in `E2E-01.log`. Then show `mcp-servers/storage/entry-type-allow-list.json` (implementer: decision only). Run the test (commands below) and point at the `authorization_denied` lines and the audit entry: the same over-reach is now refused before it happens and logged. |
| 6 | 5:00 to 5:40 | Slide 8 | Seven runs, seven fixes: each failure caught, fixed, tested, rerun (`docs/calibration-log.md`). |
| 7 | 5:40 to 6:40 | Slides 9 and 10 | One evaluation result: the holdout (86/98, rubric 13.0/16 vs 7.6) and the honest note on the cost check. The drill: Haiku 28× cheaper, caught by the test gate and the halt rule; decision to keep Sonnet. |
| 8 | 6:40 to 7:30 | Slides 11 and 12, then VS Code: `docs/adr/ADR-003-citation-list-deterministic-conversion.md` | The decision matrix (agent vs code vs human, with why) and the deterministic conversion. Show the before/after evidence in ADR-003 for about 20 seconds: before, the agent matched the citation rule in 84 of 122 outputs (68.9%); after, code builds the list from the role's own retrievals, with 20 unit tests and no regressions. |
| 9 | 7:30 to 8:20 | Slides 13 and 14 | Baseline vs after metrics (with proxies named), operations: CI on every change, runbook, sanitization. |
| 10 | 8:20 to 8:45 | Slide 15 | Close: fork path, where to start reading, what's next. |

## Commands for the screen captures

**Step 4: containerized harness** (PowerShell, in the repo folder):

```powershell
docker run -it --rm -v "${PWD}:/workspace" agentic_engineer_4
```

then inside the container:

```bash
pytest eval/ -q 2>&1 | tail -n 3
```

**Step 5: governance refusing the over-reach** (inside the container):

```bash
pytest eval/test_entry_type_scope.py -v 2>&1 | grep -E "denies|refuses|PASSED|FAILED" | head -n 20
```

then show the refusal message and audit entry directly:

```bash
python3 - <<'EOF'
import sys, types
sys.path.insert(0, "eval")
sys.modules.setdefault("anthropic", types.SimpleNamespace(Anthropic=object))
import orchestrator
audit = []
entry = {"project_id": "proj-csv", "entry_type": "review", "title": "self-review",
         "content": "I approve my own work.", "classification": "internal"}
result, _ = orchestrator.execute_tool("write_entry", entry, "implementer", "proj-csv", audit)
print("RESULT:", result)
print("AUDIT :", audit[-1])
EOF
```

Expected: `RESULT: {'error': "authorization_denied: entry_type 'review' not permitted for role 'implementer' ..."}` and an audit line with `operation: authorization_denied`. Say: this is exactly what the implementer did in E2E-01, and it is now refused in code and logged.

## Checklist against the brief's presentation requirements

- [ ] First minute: workflow, stakeholder, baseline problem, expected value (segment 1)
- [ ] Repo structure and README fork path (segment 2); Module 1 and 2 evidence (segment 3, slide 5)
- [ ] Containerized harness and end-to-end run (segment 4)
- [ ] Delegation, scoped grants, MCP storage or retrieval, one evaluation result (segments 3, 4, 7)
- [ ] Governance stopping an over-reaching agent (segment 5)
- [ ] Decision matrix and deterministic conversion (segment 8)
- [ ] Baseline vs after metrics and drill summary (segments 7, 9)
- [ ] No secrets, customer data or internal URLs on screen
- [ ] 5 to 10 minutes; link viewable without an access request (tested in a private window)
