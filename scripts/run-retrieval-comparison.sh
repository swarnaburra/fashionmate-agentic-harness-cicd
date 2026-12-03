#!/usr/bin/env bash
# Run the retrieval ground truth with both chunking strategies (in-process, real model).
# Results are written to .eval-artifacts/retrieval/ so the report can cite them.
# Both strategies always run, so they can be compared; the script still exits non-zero
# if either run crashed or fell below the 80% floor (PR #22 advisory review: `|| true`
# hid failures).
set -uo pipefail

OUT_DIR="${OUT_DIR:-.eval-artifacts/retrieval}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
FAILED=0

echo "== Paragraph chunking (default) =="
python3 mcp-servers/retrieval/run_ground_truth.py --chunking paragraph \
  --out "$OUT_DIR/ground-truth-paragraph-$STAMP.json" || { echo "paragraph run failed (exit $?)"; FAILED=1; }

echo
echo "== Semantic chunking =="
python3 mcp-servers/retrieval/run_ground_truth.py --chunking semantic \
  --out "$OUT_DIR/ground-truth-semantic-$STAMP.json" || { echo "semantic run failed (exit $?)"; FAILED=1; }

exit "$FAILED"
