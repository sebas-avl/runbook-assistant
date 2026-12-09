from retrieval import has_relevant_context, retrieve
from vector_store import build_index, save_index


def test_retrieve_returns_closest_chunks(tmp_path, monkeypatch):
    chunks = [
        {"text": "a", "source": "x.md"},
        {"text": "b", "source": "y.md"},
        {"text": "c", "source": "z.md"},
    ]
    index = build_index([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
    save_index(index, chunks, str(tmp_path))
    monkeypatch.setattr("retrieval.embed_text", lambda text: [1.0, 0.1])

    results = retrieve("any question", str(tmp_path), k=2)

    assert [r["text"] for r in results] == ["a", "c"]

# Test: TOP_K from the environment (SSM on AWS) decides how many chunks are returned
def test_retrieve_uses_top_k_from_the_environment(tmp_path, monkeypatch):
    chunks = [{"text": "a", "source": "x.md"}, {"text": "b", "source": "y.md"}]
    save_index(build_index([[1.0, 0.0], [0.0, 1.0]]), chunks, str(tmp_path))
    monkeypatch.setattr("retrieval.embed_text", lambda text: [1.0, 0.1])
    monkeypatch.setenv("TOP_K", "1")

    assert len(retrieve("any question", str(tmp_path))) == 1


# Test: MIN_SCORE from the environment changes what counts as relevant
def test_min_score_comes_from_the_environment(monkeypatch):
    chunks = [{"text": "a", "source": "x.md", "score": 0.8}]
    assert has_relevant_context(chunks)
    monkeypatch.setenv("MIN_SCORE", "0.9")
    assert not has_relevant_context(chunks)