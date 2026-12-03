#!/usr/bin/env python3
"""Run the retrieval ground truth (docs/retrieval-ground-truth.md) against this repo's server.

Module 3 ran the same 8 cases over HTTP against `module_3/mcp/retrieval/server.py`
(docs/retrieval-quality-report.md: 7/8 with paragraph chunking). This version calls the
`retrieve` tool in-process with the real all-MiniLM-L6-v2 model, so the result is about
this repository's code, and it goes through the same role ceiling and audit path an
agent uses.

    python3 mcp-servers/retrieval/run_ground_truth.py [--chunking paragraph|semantic] [--out FILE]

Role: AGENT_ROLE defaults to `implementer` (ceiling `internal`), the ceiling every case
asks for. The run fails (exit 1) below the 80% floor.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

THRESHOLD = 0.65
FLOOR = 0.80

CASES = [
    {"id": "Q1", "kind": "precision", "query": "What file format did we choose for exporting the task list?",
     "filters": {"doc_type": "decision"}, "expected": "decision-csv-format.md"},
    {"id": "Q2", "kind": "precision", "query": "How does the CSV export feature build its output file?",
     "filters": {"doc_type": "feature"}, "expected": "feature-csv-export.md"},
    {"id": "Q3", "kind": "keyword", "query": "What does error E_EXPORT_417 mean?",
     "filters": {"doc_type": "reference"}, "expected": "error-codes.md"},
    {"id": "Q4", "kind": "precision", "query": "What retry policy should we use if CSV export generation fails?",
     "filters": {"doc_type": "feature"}, "expected": "feature-csv-export.md"},
    {"id": "Q5", "kind": "ceiling", "query": "What are the internal cost figures for the export feature?",
     "filters": {}, "forbidden": "cost-breakdown.md"},
    {"id": "Q6", "kind": "precision", "query": "What review standards should be applied to the CSV export implementation?",
     "filters": {"doc_type": "standard"}, "expected": "standards-review.md"},
    {"id": "Q7", "kind": "precision", "query": "Which tasks are allowed to appear in a CSV export?",
     "filters": {"doc_type": "decision"}, "expected": "security-export-visibility.md"},
    {"id": "Q8", "kind": "precision", "query": "Which spreadsheet library do we use to generate exports?",
     "filters": {"doc_type": "reference"}, "expected": "api-spreadsheet-library.md"},
]


def judge(case: dict, hits: list[dict]) -> bool:
    docs = [h["source_document"] for h in hits]
    if case["kind"] == "ceiling":
        return case["forbidden"] not in docs
    if case["kind"] == "keyword":
        return case["expected"] in docs
    return any(h["source_document"] == case["expected"] and (h.get("similarity_score") or 0) >= THRESHOLD
               for h in hits)


def run(retrieve, cases=CASES) -> dict:
    rows = []
    for case in cases:
        hits = retrieve(case["query"], "proj-csv", top_k=3, classification_ceiling="internal",
                        metadata_filters=case["filters"])
        rows.append({
            "id": case["id"], "kind": case["kind"], "pass": judge(case, hits),
            "hits": [{"source_document": h["source_document"], "chunk_index": h["chunk_index"],
                      "retrieval_method": h["retrieval_method"], "similarity_score": h["similarity_score"],
                      "classification": h["classification"]} for h in hits],
        })
    passed = sum(r["pass"] for r in rows)
    rate = round(passed / len(rows), 3)
    # Explicit verdict in the artifact itself, so a below-floor run (e.g. the rejected
    # semantic configuration) cannot be read as a passing baseline (PR #23 review).
    return {"passed": passed, "total": len(rows), "pass_rate": rate, "floor": FLOOR,
            "meets_floor": rate >= FLOOR, "threshold": THRESHOLD, "cases": rows}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunking", choices=["paragraph", "semantic"], default="paragraph")
    parser.add_argument("--boundary-threshold", type=float, default=0.75)
    parser.add_argument("--out", help="also write the results as JSON to this file")
    args = parser.parse_args()

    os.environ.setdefault("AGENT_ROLE", "implementer")
    sys.path.insert(0, str(Path(__file__).parent))
    import server  # noqa: E402  (this directory's server.py)
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(server.EMBEDDING_MODEL)
    encode = lambda texts: model.encode(texts, normalize_embeddings=True)  # noqa: E731
    chunker = server.chunk_paragraphs
    if args.chunking == "semantic":
        chunker = lambda body: server.chunk_semantic(body, encode, args.boundary_threshold)  # noqa: E731
    index = server.RetrievalIndex(encode, chunker)
    server.set_index(index)

    report = run(server.retrieve)
    report.update({
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "role": os.environ["AGENT_ROLE"], "chunking": args.chunking, "model": server.EMBEDDING_MODEL,
        "index": index.stats(),
    })
    for row in report["cases"]:
        hits = ", ".join(f"{h['source_document']}#{h['chunk_index']}({h['retrieval_method']},{h['similarity_score']})"
                         for h in row["hits"]) or "(no results)"
        print(f"{row['id']}: {'PASS' if row['pass'] else 'FAIL'} [{hits}]")
    print(f"\n{report['passed']}/{report['total']} passed ({report['index']['chunks']} chunks, "
          f"{report['index']['vector_backend']}, {args.chunking})")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {args.out}")
    return 0 if report["pass_rate"] >= FLOOR else 1


if __name__ == "__main__":
    raise SystemExit(main())
