# Sanitization Note

Author: Swarna Burra. Scan date: 2026-12-05. Result: **no real secret, credential, private key, personal email, phone number, internal URL or customer data found.** Every hit below is a false positive (a variable name, a detection pattern, a test fixture, a documentation placeholder or a loopback address).

## What was scanned

- The full working tree of this repository, 370 files, excluding only `.git/` (`find . -path ./.git -prune -o -type f`). This includes the run transcripts under `.eval-artifacts/` (115 files) and also local, git-ignored folders: `.cache/` (36 files), `logs/` (5), `.pytest_cache/` (5) and `__pycache__/` (44 files). Scanning ignored folders is deliberately stricter than scanning only what is committed.
- Tool: `grep -rIn` (text files only; binary files skipped by `-I`) with `--exclude-dir=.git`. Git history was not scanned in this pass; the earlier check `git log --all -- logs/` returned nothing (`docs/calibration-log.md`, PR #21 row).

## Patterns and results

| Pattern (extended regex) | Looks for | Hits | Verdict |
|------|----|--|------------------|
| `sk-or-` | OpenRouter keys | 4 | False positive: redaction regexes and docs naming the pattern (`scripts/build-audit-trail.py:25`, `docs/ci-step-design.md:127`, `docs/runbook.md:194`) and a split test fixture (`eval/test_audit_trail.py:10`, `"sk-or-v1-" + "0123456789abcdef" * 2`, a fake value built to test redaction) |
| `sk-ant-` | Anthropic keys | 4 | False positive: `scripts/build-audit-trail.py:26` (redaction regex), `eval/test_policy.py:33` (policy test pattern), `docs/ci-step-design.md:127`, `docs/runbook.md:194` |
| `sk-[A-Za-z0-9_-]{20,}` | any long `sk-` token | 1 | False positive: `sample_review.py:12` `"sk-demo-1234567890abcdef"`, labelled in the file as a deliberate fake for the code-review exercise ("Deliberate issue: hardcoded secret-like value") |
| `xoxb-` | Slack bot tokens | 7 | False positive: placeholder `xoxb-your-token` in `docs/course-environment.md:25,35,75,82,499`, `scripts/run-agent.sh:38`, and the description "`xoxb-…`" at `docs/course-environment.md:112` |
| `ghp_` | GitHub tokens | 0 | none |
| `AKIA[0-9A-Z]{16}` | AWS access keys | 0 | none |
| `BEGIN [A-Z ]*PRIVATE KEY` | private keys | 0 | none |
| `api_key` (case-insensitive) | key variables and assignments | 62 lines | False positive on all 62: environment-variable **names** (`OPENROUTER_API_KEY`, `ADVISORY_REVIEW_API_KEY`, `ANTHROPIC_API_KEY`) in docs, CI and scripts; `${{ secrets.NAME }}` references in `.github/workflows/ci.yml:157,231` and test copies in `eval/test_pipeline_integrity.py:63-78`; `"test-key-not-real"` in `eval/test_reviewer_status.py:46,58,72`; the placeholder `ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY` at `docs/course-environment.md:46`; and `sample_review.py:12,29` (the fake above). The narrower check `api_key\s*[=:]\s*["']?[A-Za-z0-9_-]{12,}` matched only `sample_review.py:12`. |
| `OPENROUTER_API_KEY\s*=\s*\S` | a key value assigned in a file | 2 | False positive: `scripts/run-live.ps1:29` and `scripts/run-holdout-live.ps1:23` assign the value read from a hidden prompt (`PtrToStringAuto($bstr)`), not a literal |
| `sk-\|Bearer` in `.eval-artifacts/` and `logs/` | keys echoed into run evidence | 8 lines | False positive: "task-list" in `.eval-artifacts/runs/capstone/E2E-07.json:870,1299,1314,1718,1829,1845,1861` and "task-visibility" in `E2E-04.json:1104`; 0 hits in `logs/`; the long-token pattern `sk-or-v1-[A-Za-z0-9]{20,}\|Bearer [A-Za-z0-9._-]{20,}` matched nothing anywhere |
| Email `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}` | email addresses | 2 | False positive: template placeholder `email@example.com` at `agents/email-summarize.md:21,25` |
| Phone `(\+?1[ .-]?)?\(?[0-9]{3}\)?[ .-][0-9]{3}[ .-][0-9]{4}` | phone numbers | 0 | none |
| IPv4 `([0-9]{1,3}\.){3}[0-9]{1,3}` | internal addresses | 5 | False positive: loopback `127.0.0.1` (`scripts/start-mcp-servers.sh:25,26`, `mcp-servers/storage/server.py:368`, `mcp-servers/retrieval/server.py:402`) and bind-all `0.0.0.0` (`Dockerfile:16`). No `10.x`, `192.168.x` or `172.16-31.x` address (`http://10\.` and `192\.168\.`: 0 hits) |
| `https?://` hosts (all, counted) | internal URLs | 57 distinct hosts | All public (github.com, huggingface.co, openrouter.ai, arxiv.org, doi.org, course and tool sites). `http://localhost:8501` (Streamlit, 3 hits in `CLAUDE.md:107` and `docs/course-environment.md:380`) is a local default. `http://localhost:8080` appears only in `.cache/huggingface/xet/logs/xet_20261203T090326999+0000_8.log:14`, a library default in a git-ignored cache log |
| Local user paths `C:\Users`, `C:/Users`, `/home/<name>`, the local account name | personal identifiers in paths | 0 real | 18 lines matched `/users/` case-insensitively, all in `.eval-artifacts/runs/holdout-capstone/HO-0{4,5,6,7}.json`: API route text such as `POST /users/register` from the synthetic FashionMate tasks. No local profile path or account name appears outside the ignored `.cache/` |
| Personal names (`approver` values; `author/owner/reviewed by/approved by/contact` followed by a capitalised two-word name; `Mr./Ms./Dr.`) | names of real people | 0 real | The heuristic matched only ordinary phrases ("Contact your project", "approved by the product", "Owner**: API Platform"). Names present are the author handle `swarna`/`swarnaburra` (14 files) and the public course author's handles `jeffheaton` and `heatonresearch` (`docs/course-environment.md`, `CLAUDE.md:49`, `skills/rebuild-and-deploy/SKILL.md`). The words "jeff", "jefferson", "jeffrey" occur only in the MiniLM model vocabulary file under `.cache/` |

Secret-like files: `find` for `credentials*.json`, `token.json`, `google_cred.json`, `.env`, `*.pem`, `*.key`, `id_rsa*`, `secrets.toml` returned **no files**.

## Controls confirmed

- **`logs/` is ignored.** `.gitignore` lines 239-240:
  ```
  # Local MCP audit logs and stores: may contain project data; never commit (capstone sanitization).
  logs/
  ```
  The five local files there (`coursetools-audit-log.jsonl`, `human-approvals.jsonl`, `retrieval-audit-log.jsonl`, `storage-audit-log.jsonl`, `storage-store.json`) are not part of the submission.
- **Google credentials ignored or absent.** `.gitignore` lines 5-7: `token.json`, `credentials*.json`, `google_cred.json`; none of these files exists in the tree. Also ignored: `.memory/storage.db` and `.memory/storage-audit.log` (lines 3-4), `.env` (line 167), `.cache/` (line 8), `.streamlit/secrets.toml`.
- **Approver labels are role labels, not names.** `eval/human_approval.py:49` `APPROVER_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,39}$")`, and line 78 rejects anything else with "approver must be a role label such as engineering-lead, not a personal name". Every `approver` value in the tree is `engineering-lead` (20), `no-human` (32, runs with checkpoints off) or the template text `<role label, not a personal name>` (1).
- **Transcripts hold only synthetic data.** Every `classification` value in `.eval-artifacts/runs/capstone/` and `holdout-capstone*/` is `internal` (1,286) or `public` (111). Every `source_document` is from the synthetic corpus: the eight CSV-export documents in `.memory/reference/` and the simulated FashionMate documents used by the holdout (`api-design-guidelines.md`, `incident-report-2024-q3.md`, `postmortem-lessons.md`). The one `confidential` corpus document, `.memory/reference/cost-breakdown.md` (synthetic figures), is not mentioned in any file under `.eval-artifacts/`, which is consistent with the retrieval ceilings. No customer data: the data is representative, not real (`docs/capstone/00-scope-and-inventory.md`, section 2).
- **The OpenRouter key is passed by name and read at a hidden prompt.** `scripts/run-live.ps1:27` uses `Read-Host ... -AsSecureString`, line 30 zeroes the buffer, and line 39 passes `-e OPENROUTER_API_KEY` with no value, so the key is not on the command line, in a transcript or in the repository (header comment, lines 3-5). `scripts/run-holdout-live.ps1` does the same. CI keys are GitHub repository secrets injected per step (`.github/workflows/ci.yml:157,231`).
- **Redaction as a second line.** `scripts/build-audit-trail.py:25-26` redacts `sk-or-` and `sk-ant-` shaped values from the CI audit trail; `eval/test_audit_trail.py` tests it with a fake key.

## Items to note, not to remove

- `sample_review.py` carries a deliberate fake secret (`sk-demo-...`) as review-exercise material. It is not a working key. It could be renamed to an obviously fake value (for example `NOT-A-REAL-KEY`) to stop future scanners flagging it.
- `docs/course-environment.md` keeps course boilerplate placeholders (`xoxb-your-token`, `$ANTHROPIC_API_KEY`). No values.
