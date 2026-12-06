#!/usr/bin/env bash
# Build the capstone submission PDFs from the Markdown sources in docs/.
# Requires pandoc, xelatex and graphviz (dot). Output: docs/submission/*.pdf
# Usage (repo root): bash scripts/build_submission_pdfs.sh
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=docs/submission
TMP=$(mktemp -d)
mkdir -p "$OUT"

dot -Tpng -Gdpi=180 "$OUT/workflow.dot" -o "$OUT/workflow.png"

PANDOC_OPTS=(
  --pdf-engine=xelatex
  -V mainfont="DejaVu Sans" -V monofont="DejaVu Sans Mono"
  -V fontsize=10pt -V geometry:margin=2cm -V colorlinks=true -V linkcolor=blue -V urlcolor=blue
  -V tables=true --resource-path=".:docs:$OUT"
  --lua-filter="$OUT/breakable-code.lua"
)

# Mermaid does not render in LaTeX: swap the architecture flowchart for the Graphviz image.
python3 - "$TMP/architecture.md" <<'PY'
import re, sys
s = open("docs/architecture.md", encoding="utf-8").read()
s = re.sub(r"```mermaid.*?```",
           "![Workflow: gates, loop-back and human checkpoints](docs/submission/workflow.png){ width=85% }",
           s, count=1, flags=re.S)
open(sys.argv[1], "w", encoding="utf-8").write(s)
PY

build() {  # build <source.md> <output.pdf> <title>
  pandoc "$1" -o "$OUT/$2" "${PANDOC_OPTS[@]}" -M title="$3" -M author="Swarna Burra" -M date="$(date +%Y-%m-%d)" \
    --shift-heading-level-by=0 -V documentclass=article
  echo "built $OUT/$2"
}

build "$TMP/architecture.md"      01-architecture-writeup.pdf "Architecture Write-up"
build docs/impact-report.md       02-impact-report-and-drill.pdf "Impact Report and Tool-Evolution Drill"
build docs/one-pager.md           03-one-pager.pdf "One-pager"
build docs/runbook.md             04-runbook.pdf "Operations Runbook"

# ADR package: all ADRs in order, one document.
{ for f in docs/adr/ADR-*.md; do cat "$f"; printf '\n\n\\newpage\n\n'; done; } > "$TMP/adrs.md"
build "$TMP/adrs.md"              05-adr-package.pdf "ADR Package (ADR-001 to ADR-009)"

build docs/rubric-self-check.md   06-rubric-self-check.pdf "Rubric Self-Check"
build docs/sanitization-note.md   07-sanitization-note.pdf "Sanitization Note"

rm -rf "$TMP"
