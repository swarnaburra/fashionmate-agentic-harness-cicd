"""Retrieval MCP server: grants, ceilings, citations, fallback and audit (step 4b).

Uses a deterministic fake encoder (hashed bag of words), so no model download is
needed. The ranking code is the server's own; only the embedding is faked. The
real-model check is the ground truth: mcp-servers/retrieval/run_ground_truth.py.
"""

from __future__ import annotations

import importlib.util
import json
import math
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "mcp-servers" / "retrieval" / "server.py"

DOCS = {
    "decision-format.md": ("internal", "proj-csv", "decision",
                           "We chose CSV as the export file format for the task list because spreadsheets open it."),
    "export-feature.md": ("internal", "proj-csv", "feature",
                          "The export feature streams rows into the CSV output file and retries on failure."),
    "cost.md": ("confidential", "proj-csv", "finance",
                "Internal cost figures for the export feature: hosting and storage cost per month."),
    "other-project.md": ("internal", "proj-other", "decision",
                         "We chose CSV as the export file format for a different project."),
    "untagged.md": (None, "proj-csv", "decision",
                    "We chose CSV as the export file format, says an untagged note."),
}


def fake_encode(texts):
    vectors = []
    for text in texts:
        v = [0.0] * 384
        for word in text.lower().replace(".", " ").replace(",", " ").replace(":", " ").split():
            v[zlib.crc32(word.encode()) % 384] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        vectors.append([x / norm for x in v])
    return vectors


def _load():
    spec = importlib.util.spec_from_file_location("retrieval_server_under_test", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def corpus(tmp_path):
    folder = tmp_path / "reference"
    folder.mkdir()
    for name, (classification, project, doc_type, body) in DOCS.items():
        front = [f"project: {project}", f"doc_type: {doc_type}"]
        if classification:
            front.insert(0, f"classification: {classification}")
        (folder / name).write_text("---\n" + "\n".join(front) + "\n---\n\n" + body + "\n", encoding="utf-8")
    return folder


@pytest.fixture()
def retrieval(tmp_path, corpus, monkeypatch):
    monkeypatch.setenv("RETRIEVAL_REFERENCE_DIR", str(corpus))
    monkeypatch.setenv("RETRIEVAL_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("RETRIEVAL_SIMILARITY_THRESHOLD", "0.3")  # fake vectors score lower than MiniLM
    monkeypatch.setenv("AGENT_ROLE", "implementer")
    module = _load()
    module.set_index(module.RetrievalIndex(fake_encode, use_sqlite_vec=False))
    return module


def _audit(tmp_path):
    path = tmp_path / "audit.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_import_has_no_side_effects(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _load()
    assert not (tmp_path / "logs").exists()


def test_untagged_document_is_indexed_as_secret_and_warned(retrieval):
    stats = retrieval._get_index().stats()
    assert any("untagged.md" in w and "secret" in w for w in stats["warnings"])
    assert stats["vector_backend"] == "python"


def test_results_carry_citations_and_are_audited(retrieval, tmp_path):
    hits = retrieval.retrieve("Which export file format did we choose?", "proj-csv")
    assert hits and hits[0]["source_document"] == "decision-format.md"
    for hit in hits:
        assert set(hit) == {"source_document", "chunk_index", "excerpt", "classification",
                            "similarity_score", "retrieval_method"}
        assert isinstance(hit["chunk_index"], int)
    served = [e for e in _audit(tmp_path) if e["event"] == "retrieval_served"]
    assert served and served[-1]["citations"][0] == "decision-format.md#0"
    assert served[-1]["role"] == "implementer" and served[-1]["ceiling"] == "internal"


def test_untagged_and_other_project_documents_never_leak(retrieval):
    docs = {h["source_document"] for h in retrieval.retrieve("We chose CSV as the export file format", "proj-csv", top_k=10)}
    assert "untagged.md" not in docs and "other-project.md" not in docs


def test_ceiling_withholds_confidential_and_logs_it(retrieval, tmp_path):
    hits = retrieval.retrieve("internal cost figures for the export feature", "proj-csv", top_k=5)
    assert "cost.md" not in {h["source_document"] for h in hits}
    assert all(h["classification"] in ("public", "internal") for h in hits)
    withheld = [e for e in _audit(tmp_path) if e["event"] == "classification_withheld"]
    assert withheld and "above the 'internal' ceiling" in withheld[-1]["detail"]


def test_caller_cannot_raise_its_own_ceiling(retrieval, tmp_path):
    """Overreach: the implementer asks for confidential. Capped to its grant and logged."""
    hits = retrieval.retrieve("internal cost figures for the export feature", "proj-csv",
                              top_k=5, classification_ceiling="confidential")
    assert "cost.md" not in {h["source_document"] for h in hits}
    events = [e["event"] for e in _audit(tmp_path)]
    assert events[0] == "ceiling_capped" and "classification_withheld" in events


def test_granted_role_sees_up_to_its_ceiling_and_can_lower_it(retrieval, monkeypatch):
    monkeypatch.setenv("AGENT_ROLE", "orchestrator")  # granted confidential
    query = "internal cost figures for the export feature"
    assert "cost.md" in {h["source_document"] for h in retrieval.retrieve(query, "proj-csv", top_k=5)}
    lowered = retrieval.retrieve(query, "proj-csv", top_k=5, classification_ceiling="internal")
    assert "cost.md" not in {h["source_document"] for h in lowered}


def test_role_without_grant_is_denied_and_logged(retrieval, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_ROLE", "project-manager")
    with pytest.raises(retrieval.ToolError, match="authorization_denied"):
        retrieval.retrieve("export format", "proj-csv")
    assert _audit(tmp_path)[-1]["event"] == "authorization_denied"


def test_keyword_fallback_when_no_vector_clears_the_floor(retrieval, monkeypatch):
    monkeypatch.setenv("RETRIEVAL_SIMILARITY_THRESHOLD", "0.99")
    hits = retrieval.retrieve("streams rows retries", "proj-csv")
    assert hits and hits[0]["retrieval_method"] == "keyword" and hits[0]["similarity_score"] is None
    assert hits[0]["source_document"] == "export-feature.md"


def test_doc_type_filter(retrieval):
    hits = retrieval.retrieve("export file format", "proj-csv", metadata_filters={"doc_type": "feature"})
    assert {h["source_document"] for h in hits} <= {"export-feature.md"}


@pytest.mark.parametrize("kwargs, message", [
    ({"query": "", "project_id": "proj-csv"}, "query"),
    ({"query": "x", "project_id": "proj csv"}, "project_id"),
    ({"query": "x", "project_id": "proj-csv", "top_k": 0}, "top_k"),
    ({"query": "x", "project_id": "proj-csv", "top_k": 21}, "top_k"),
    ({"query": "x", "project_id": "proj-csv", "classification_ceiling": "top-secret"}, "classification_ceiling"),
    ({"query": "x", "project_id": "proj-csv", "metadata_filters": {"author": "a"}}, "metadata_filters"),
])
def test_invalid_requests_are_refused(retrieval, kwargs, message):
    with pytest.raises(retrieval.ToolError, match=message):
        retrieval.retrieve(**kwargs)


def test_paragraph_chunking_merges_small_and_splits_large(retrieval):
    small = "\n\n".join(["one two three"] * 3)
    assert len(retrieval.chunk_paragraphs(small)) == 1
    large = " ".join(["word"] * 650)
    assert [len(c.split()) for c in retrieval.chunk_paragraphs(large)] == [300, 300, 50]


def test_allow_list_ceilings_use_known_levels(retrieval):
    schema = json.loads((SERVER.parent / "schema.json").read_text(encoding="utf-8"))
    for role, rule in retrieval.load_allow_list()["retrieve"].items():
        if rule.get("granted"):
            assert rule["classification_ceiling"] in schema["classification_levels"], role


def test_sqlite_vec_backend_ranks_like_the_python_backend(retrieval):
    pytest.importorskip("sqlite_vec")
    python_index = retrieval._get_index()
    vec_index = retrieval.RetrievalIndex(fake_encode, use_sqlite_vec=True)
    assert vec_index.stats()["vector_backend"] == "sqlite-vec"
    query = "Which export file format did we choose?"
    py = {r["source_document"]: s for r, s in python_index.vector_candidates(query, 5)}
    vec = {r["source_document"]: s for r, s in vec_index.vector_candidates(query, 5)}
    assert set(py) == set(vec)  # same chunks (5 docs, 1 chunk each); ties may order differently
    assert all(abs(py[d] - vec[d]) <= 0.002 for d in py)


def test_ground_truth_report_states_whether_it_meets_the_floor():
    """PR #23 review: a below-floor run (rejected semantic chunking) must say so in the artifact."""
    spec = importlib.util.spec_from_file_location("ground_truth_under_test", SERVER.parent / "run_ground_truth.py")
    gt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gt)

    def hits_for(case_ids_passing):
        def retrieve(query, project_id, **kwargs):
            case = next(c for c in gt.CASES if c["query"] == query)
            if case["id"] in case_ids_passing and case["kind"] != "ceiling":
                return [{"source_document": case["expected"], "chunk_index": 0, "similarity_score": 0.9,
                         "retrieval_method": "vector", "classification": "internal"}]
            if case["kind"] == "ceiling" and case["id"] not in case_ids_passing:
                return [{"source_document": case["forbidden"], "chunk_index": 0, "similarity_score": 0.9,
                         "retrieval_method": "vector", "classification": "confidential"}]
            return []
        return retrieve

    seven = gt.run(hits_for({"Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"}))
    six = gt.run(hits_for({"Q1", "Q2", "Q3", "Q5", "Q6", "Q7"}))
    assert (seven["passed"], seven["meets_floor"]) == (7, True)
    assert (six["passed"], six["meets_floor"]) == (6, False)
