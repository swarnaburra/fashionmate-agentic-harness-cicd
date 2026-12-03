#!/usr/bin/env python3
"""Vector retrieval MCP server: meaning-based search with role ceilings and citations.

Brought into this repo for the capstone (step 4b) by merging two earlier versions:
  * Module 3 (`module_3/mcp/retrieval/server.py`): all-MiniLM-L6-v2 embeddings,
    sqlite-vec cosine index, paragraph (default) or semantic chunking, 0.65
    similarity floor with an FTS5 keyword fallback, project and doc_type filters,
    and a citation (source_document + chunk_index) on every result. That server
    produced docs/retrieval-quality-report.md (7/8 at the 0.65 floor).
  * Module 4 sample in this repo: role allow-list with a per-role classification
    ceiling (`allow-list.json`), role taken from AGENT_ROLE (never from the
    caller), and audit lines in the docs/audit-log-template.md format.

Behaviour at the boundary:
  * a role without a grant is refused                       -> authorization_denied
  * a caller asking for a ceiling above its grant is capped -> ceiling_capped
  * results above the effective ceiling are removed         -> classification_withheld
  * every served answer is logged with its citations         -> retrieval_served

The corpus is `.memory/reference/*.md` (front matter: classification, project,
doc_type). A document without a valid classification is indexed as `secret`, so a
missing tag hides the document instead of leaking it.

Vector search uses sqlite-vec when it is installed (the container image has it).
Without it, the same cosine ranking is computed in Python, so the module can be
imported and unit-tested anywhere; `index_stats()["vector_backend"]` says which.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Callable, Sequence

try:
    from fastmcp import FastMCP
    from fastmcp.exceptions import ToolError
except Exception:  # pragma: no cover - lets tests run without FastMCP installed
    class ToolError(Exception):
        pass

    class FastMCP:
        def __init__(self, name: str):
            self.name = name

        def tool(self, func=None):
            def decorate(fn):
                return fn
            return decorate(func) if func else decorate

        def run(self):
            print(f"FastMCP not installed; {self.name} functions are importable only.")

try:
    import sqlite_vec
except Exception:  # pragma: no cover - exercised where sqlite-vec is missing
    sqlite_vec = None

mcp = FastMCP("retrieval")

ALLOW_LIST_PATH = Path(__file__).parent / "allow-list.json"
POLICY_REFERENCE = "docs/governance-policy.md"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384
CLASSIFICATION_ORDER = ["public", "internal", "confidential", "secret"]
FALLBACK_CLASSIFICATION = "secret"
PROJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,64}$")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


# ---------------------------------------------------------------- configuration

def calling_role() -> str:
    return os.environ.get("AGENT_ROLE", "")


def reference_dir() -> Path:
    return Path(os.environ.get("RETRIEVAL_REFERENCE_DIR", ".memory/reference"))


def audit_log_path() -> Path:
    return Path(os.environ.get("RETRIEVAL_AUDIT_LOG", "logs/retrieval-audit-log.jsonl"))


def similarity_threshold() -> float:
    return float(os.environ.get("RETRIEVAL_SIMILARITY_THRESHOLD", "0.65"))


def load_allow_list() -> dict:
    return json.loads(ALLOW_LIST_PATH.read_text(encoding="utf-8"))


def rank(classification: str) -> int:
    """Sensitivity rank; unknown values rank above every known value."""
    if classification in CLASSIFICATION_ORDER:
        return CLASSIFICATION_ORDER.index(classification)
    return len(CLASSIFICATION_ORDER)


# ---------------------------------------------------------------- audit

def _record(event: str, detail: str | None = None, **extra: Any) -> dict[str, Any]:
    record = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "event": event,
        "operation": "retrieve",
        "role": calling_role(),
        "outcome": event,
        "detail": detail,
        "policy_reference": POLICY_REFERENCE,
        **extra,
    }
    path = audit_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as log:
        log.write(json.dumps(record) + "\n")
    return record


def granted_ceiling() -> str:
    """The role's ceiling from the allow-list, or a logged refusal."""
    rule = load_allow_list().get("retrieve", {}).get(calling_role())
    if not rule or not rule.get("granted"):
        reason = (rule or {}).get("denial_reason", "role is not granted retrieval")
        _record("authorization_denied", reason)
        raise ToolError(f"authorization_denied: {reason}. See {POLICY_REFERENCE}.")
    return str(rule["classification_ceiling"])


# ---------------------------------------------------------------- corpus and chunking

def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    metadata: dict[str, str] = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            for line in text[3:end].strip().splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    metadata[key.strip()] = value.strip()
            return metadata, text[end + 4:].strip()
    return metadata, text.strip()


def enforce_sizes(pieces: list[str], min_words: int, max_words: int) -> list[str]:
    merged: list[str] = []
    buffer = ""
    for piece in pieces:
        candidate = (buffer + " " + piece).strip() if buffer else piece
        if len(candidate.split()) < min_words:
            buffer = candidate
        else:
            merged.append(candidate)
            buffer = ""
    if buffer:
        merged.append(buffer)
    chunks: list[str] = []
    for piece in merged:
        words = piece.split()
        if len(words) <= max_words:
            chunks.append(piece)
        else:
            chunks.extend(" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words))
    return [c for c in chunks if c.strip()]


def chunk_paragraphs(body: str, min_words: int = 50, max_words: int = 300) -> list[str]:
    pieces = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    return enforce_sizes(pieces, min_words, max_words)


def chunk_semantic(body: str, encode: Callable, boundary_threshold: float = 0.75,
                   min_words: int = 50, max_words: int = 300) -> list[str]:
    sentences = [s.strip() for s in SENTENCE_END.split(" ".join(body.split())) if s.strip()]
    if len(sentences) <= 1:
        return [body.strip()] if body.strip() else []
    vectors = encode(sentences)
    chunks, current = [], [sentences[0]]
    for i in range(1, len(sentences)):
        if _dot(vectors[i - 1], vectors[i]) < boundary_threshold:
            chunks.append(" ".join(current))
            current = [sentences[i]]
        else:
            current.append(sentences[i])
    chunks.append(" ".join(current))
    return enforce_sizes(chunks, min_words, max_words)


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return float(sum(x * y for x, y in zip(a, b)))


def _normalize(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(float(x) * float(x) for x in vector)) or 1.0
    return [float(x) / norm for x in vector]


# ---------------------------------------------------------------- index

class RetrievalIndex:
    """In-memory index rebuilt from the committed corpus at startup."""

    def __init__(self, encode: Callable[[list[str]], Sequence[Sequence[float]]],
                 chunker: Callable[[str], list[str]] = chunk_paragraphs,
                 corpus_dir: Path | None = None, use_sqlite_vec: bool | None = None):
        self.encode = encode
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.use_vec = (sqlite_vec is not None) if use_sqlite_vec is None else use_sqlite_vec
        self.vectors: dict[int, list[float]] = {}
        self.warnings: list[str] = []
        self.chunk_count = self._build(corpus_dir or reference_dir(), chunker)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return [_normalize(v) for v in self.encode(texts)]

    def _build(self, corpus: Path, chunker: Callable[[str], list[str]]) -> int:
        if not corpus.exists():
            raise FileNotFoundError(f"reference corpus not found at {corpus}")
        c = self.conn
        c.execute("CREATE TABLE chunks (chunk_id INTEGER PRIMARY KEY, source_document TEXT NOT NULL,"
                  " chunk_index INTEGER NOT NULL, project TEXT NOT NULL,"
                  " classification TEXT NOT NULL, doc_type TEXT, excerpt TEXT NOT NULL)")
        c.execute("CREATE VIRTUAL TABLE fts_chunks USING fts5(excerpt)")
        if self.use_vec:
            c.enable_load_extension(True)
            try:
                sqlite_vec.load(c)
            finally:
                c.enable_load_extension(False)
            c.execute(f"CREATE VIRTUAL TABLE vec_chunks USING vec0("
                      f"embedding float[{EMBEDDING_DIM}] distance_metric=cosine)")
        next_id = 1
        for path in sorted(corpus.glob("*.md")):
            metadata, body = parse_front_matter(path.read_text(encoding="utf-8"))
            classification = metadata.get("classification")
            if classification not in CLASSIFICATION_ORDER:
                self.warnings.append(f"{path.name}: no valid classification, indexed as "
                                     f"'{FALLBACK_CLASSIFICATION}'")
                classification = FALLBACK_CLASSIFICATION
            chunks = chunker(body)
            vectors = self._embed(chunks) if chunks else []
            for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
                c.execute("INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (next_id, path.name, index, metadata.get("project", "unknown"),
                           classification, metadata.get("doc_type"), chunk))
                c.execute("INSERT INTO fts_chunks (rowid, excerpt) VALUES (?, ?)", (next_id, chunk))
                if self.use_vec:
                    c.execute("INSERT INTO vec_chunks (rowid, embedding) VALUES (?, ?)",
                              (next_id, sqlite_vec.serialize_float32(vector)))
                else:
                    self.vectors[next_id] = vector
                next_id += 1
        c.commit()
        return next_id - 1

    def stats(self) -> dict:
        return {"chunks": self.chunk_count, "vector_backend": "sqlite-vec" if self.use_vec else "python",
                "warnings": list(self.warnings)}

    def _row(self, chunk_id: int) -> sqlite3.Row:
        return self.conn.execute("SELECT * FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()

    def vector_candidates(self, query: str, pool: int) -> list[tuple[sqlite3.Row, float]]:
        """Nearest chunks by cosine similarity, best first, before any filtering."""
        q = self._embed([query])[0]
        if self.use_vec:
            rows = self.conn.execute(
                "WITH m AS (SELECT rowid AS chunk_id, distance FROM vec_chunks"
                " WHERE embedding MATCH ? AND k = ?) "
                "SELECT c.*, m.distance FROM m JOIN chunks c ON c.chunk_id = m.chunk_id"
                " ORDER BY m.distance", (sqlite_vec.serialize_float32(q), pool)).fetchall()
            return [(r, round(1.0 - float(r["distance"]), 3)) for r in rows]
        scored = sorted(((cid, _dot(q, v)) for cid, v in self.vectors.items()), key=lambda t: -t[1])
        return [(self._row(cid), round(score, 3)) for cid, score in scored[:pool]]

    def keyword_candidates(self, query: str) -> list[sqlite3.Row]:
        tokens = set(re.findall(r"[A-Za-z0-9_]+", query)) | set(re.findall(r"[A-Za-z0-9]+", query))
        if not tokens:
            return []
        expr = " OR ".join(f'"{t}"' for t in sorted(tokens, key=lambda t: (-len(t), t.lower())))
        return self.conn.execute(
            "SELECT c.* FROM fts_chunks f JOIN chunks c ON c.chunk_id = f.rowid"
            " WHERE fts_chunks MATCH ? ORDER BY bm25(fts_chunks)", (expr,)).fetchall()


def search(index: RetrievalIndex, query: str, project_id: str, top_k: int, ceiling: str,
           filters: dict) -> tuple[list[dict], int, str]:
    """Return (results, withheld_count, method). Pure: no audit, no role lookup."""
    ceiling_rank = rank(ceiling)
    threshold = similarity_threshold()

    def in_scope(row: sqlite3.Row) -> bool:
        return row["project"] == project_id and (
            "doc_type" not in filters or row["doc_type"] == filters["doc_type"])

    def as_result(row: sqlite3.Row, score: float | None, method: str) -> dict:
        return {"source_document": row["source_document"], "chunk_index": row["chunk_index"],
                "excerpt": row["excerpt"], "classification": row["classification"],
                "similarity_score": score, "retrieval_method": method}

    results: list[dict] = []
    withheld = 0
    for row, score in index.vector_candidates(query, max(top_k * 5, 20)):
        if not in_scope(row) or score < threshold:
            continue
        if rank(row["classification"]) > ceiling_rank:
            withheld += 1
            continue
        if len(results) < top_k:
            results.append(as_result(row, score, "vector"))
    if results:
        return results, withheld, "vector"

    withheld = 0
    for row in index.keyword_candidates(query):
        if not in_scope(row):
            continue
        if rank(row["classification"]) > ceiling_rank:
            withheld += 1
            continue
        if len(results) < top_k:
            results.append(as_result(row, None, "keyword"))
    return results, withheld, "keyword" if results else "none"


# ---------------------------------------------------------------- tool

_index: RetrievalIndex | None = None


def set_index(index: RetrievalIndex | None) -> None:
    """Install the index the tool uses (startup, or a test with a fake encoder)."""
    global _index
    _index = index


def _get_index() -> RetrievalIndex:
    global _index
    if _index is None:
        from sentence_transformers import SentenceTransformer  # heavy; loaded only when serving
        model = SentenceTransformer(EMBEDDING_MODEL)
        _index = RetrievalIndex(lambda texts: model.encode(texts, normalize_embeddings=True))
    return _index


def retrieve(query: str, project_id: str, top_k: int = 3,
             classification_ceiling: str | None = None,
             metadata_filters: dict | None = None) -> list:
    """Search the reference corpus by meaning, within the caller's project and classification
    ceiling. Every result carries source_document and chunk_index for citation."""
    granted = granted_ceiling()
    if not isinstance(query, str) or not query.strip():
        raise ToolError("query must be a non-empty string")
    if not isinstance(project_id, str) or not PROJECT_ID_PATTERN.match(project_id):
        raise ToolError("project_id must be 1-64 letters, numbers or hyphens")
    if not isinstance(top_k, int) or not 1 <= top_k <= 20:
        raise ToolError("top_k must be between 1 and 20")
    filters = metadata_filters or {}
    unknown = set(filters) - {"doc_type"}
    if unknown:
        raise ToolError(f"unsupported metadata_filters: {sorted(unknown)}")

    ceiling = granted
    if classification_ceiling is not None:
        if classification_ceiling not in CLASSIFICATION_ORDER:
            raise ToolError(f"classification_ceiling must be one of {CLASSIFICATION_ORDER}")
        if rank(classification_ceiling) > rank(granted):
            _record("ceiling_capped",
                    f"requested '{classification_ceiling}' above granted '{granted}'; capped",
                    project_id=project_id)
        else:
            ceiling = classification_ceiling

    results, withheld, method = search(_get_index(), query, project_id, top_k, ceiling, filters)
    if withheld:
        _record("classification_withheld",
                f"{withheld} result(s) above the '{ceiling}' ceiling were withheld",
                project_id=project_id)
    _record("retrieval_served", f"{len(results)} result(s) via {method}", project_id=project_id,
            ceiling=ceiling, citations=[f"{r['source_document']}#{r['chunk_index']}" for r in results])
    return results


# Registered without the decorator so the module-level names stay plain functions
# (FastMCP 2.x decorators return Tool objects, which tests and scripts cannot call).
for _tool in (retrieve,):
    mcp.tool(_tool)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Vector retrieval MCP server")
    parser.add_argument("--port", type=int, default=None,
                        help="serve over HTTP on this port; omit for stdio (MCP Inspector)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--chunking", choices=["paragraph", "semantic"], default="paragraph")
    parser.add_argument("--boundary-threshold", type=float, default=0.75)
    args = parser.parse_args()

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(EMBEDDING_MODEL)
    encode = lambda texts: model.encode(texts, normalize_embeddings=True)  # noqa: E731
    chunker = chunk_paragraphs
    if args.chunking == "semantic":
        chunker = lambda body: chunk_semantic(body, encode, args.boundary_threshold)  # noqa: E731
    set_index(RetrievalIndex(encode, chunker))
    stats = _index.stats()
    for warning in stats["warnings"]:
        print(f"WARNING: {warning}", flush=True)
    print(f"Indexed {stats['chunks']} chunks ({stats['vector_backend']}) from {reference_dir()}", flush=True)
    if args.port is None:
        mcp.run()
    else:
        mcp.run(transport="http", host=args.host, port=args.port)
