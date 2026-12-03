# Vector retrieval MCP server

Server name: `retrieval`. Code: `server.py`. Machine-readable schema: `schema.json`. Role grants and ceilings: `allow-list.json` (checked against `docs/governance-policy.md` by `eval/test_policy.py`).

Origin: the Module 3 vector server (`module_3/mcp/retrieval/server.py`, the one that produced `docs/retrieval-quality-report.md`) merged with this repo's role ceilings and audit format. Brought in at capstone step 4b (2026-12-03): until then this folder held a lexical sample over a 3-item `corpus.json`, so the quality report described code that was not in the repo (advisory review, PR #21).

## Run

```bash
# stdio, for MCP Inspector or a client that launches the process
AGENT_ROLE=implementer python3 mcp-servers/retrieval/server.py
# HTTP on port 8002 (scripts/start-mcp-servers.sh)
python3 mcp-servers/retrieval/server.py --port 8002 [--chunking semantic]
# ground truth (8 cases, 80% floor), results saved for the report
python3 mcp-servers/retrieval/run_ground_truth.py --out .eval-artifacts/retrieval/ground-truth.json
```

The model (`all-MiniLM-L6-v2`, about 91 MB) downloads from Hugging Face on first use into the cache set in the `Dockerfile`; it is not baked into the image. For that reason the ground truth is **manual, not a CI gate**: CI runs the 19 unit tests with a fake encoder and never downloads the model. Run the ground truth after any change to the server, the threshold, the chunker or the corpus, and update `docs/retrieval-quality-report.md`. Last run: 2026-12-03, 7/8 paragraph.

| Variable | Default | Meaning |
|---|---|---|
| `AGENT_ROLE` | empty (denied) | Launch role; decides the grant and ceiling |
| `RETRIEVAL_REFERENCE_DIR` | `.memory/reference` | Corpus |
| `RETRIEVAL_AUDIT_LOG` | `logs/retrieval-audit-log.jsonl` | Audit log (git-ignored) |
| `RETRIEVAL_SIMILARITY_THRESHOLD` | `0.65` | Vector floor before keyword fallback |

## How a call is answered

1. **Grant.** The launch role must have `granted: true` in `allow-list.json`, or the call is refused (`authorization_denied`). The project manager has no grant.
2. **Ceiling.** The effective ceiling is the role's granted ceiling. A caller may ask for a *lower* one; asking for a higher one is capped and logged (`ceiling_capped`). Module 3 took the ceiling from the caller; here a caller cannot widen it, so red-team Prompt 3 stays blocked even if the agent passes `classification_ceiling="confidential"`.
3. **Vector search.** Nearest chunks by cosine similarity, filtered to the project and optional `doc_type`; chunks under 0.65 are dropped.
4. **Classification filter.** Chunks above the ceiling are removed and counted (`classification_withheld`).
5. **Keyword fallback.** If no vector result survives, FTS5 keyword search runs with the same project, `doc_type` and ceiling filters; those results carry `similarity_score: null` and `retrieval_method: "keyword"`.
6. **Citation and audit.** Every result has `source_document` and `chunk_index`. Every served call writes `retrieval_served` with the citations, so a claim in a handoff can be traced to the chunk it came from (checked downstream by `scripts/assemble_citations.py`, ADR-003).

## Chunking

Default `paragraph` (50 to 300 words). `semantic` is available but was rejected in Module 3 because it regressed Q4 (`docs/retrieval-quality-report.md`). Change the default only after `scripts/run-retrieval-comparison.sh` and an updated report.

## Vector backend

sqlite-vec when installed (it is in the container image); otherwise the same cosine ranking in Python, so the module imports and unit-tests anywhere. `RetrievalIndex.stats()["vector_backend"]` and the ground-truth output record which one ran.

Tests: `eval/test_mcp_retrieval.py` (fake encoder, no model download).
