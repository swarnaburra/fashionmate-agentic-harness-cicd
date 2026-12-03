#!/usr/bin/env bash
# Run the retrieval ground truth with both chunking strategies (in-process, real model).
# Results are written to .eval-artifacts/retrieval/ so the report can cite them.
set -euo pipefail

OUT_DIR="${OUT_DIR:-.eval-artifacts/retrieval}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"

echo "== Paragraph chunking (default) =="
python3 mcp-servers/retrieval/run_ground_truth.py --chunking paragraph \
  --out "$OUT_DIR/ground-truth-paragraph-$STAMP.json" || true

echo
echo "== Semantic chunking =="
python3 mcp-servers/retrieval/run_ground_truth.py --chunking semantic \
  --out "$OUT_DIR/ground-truth-semantic-$STAMP.json" || true
