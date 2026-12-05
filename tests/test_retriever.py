"""
Tests for TF-IDF Policy Retriever.
Verifies document loading, chunking, and similarity search.
"""
from app.retriever import get_retriever
from app.config import MIN_SCORE


def test_retriever_loads_chunks():
    retriever = get_retriever()
    assert len(retriever.chunks) > 0, "Retriever should load chunks from knowledge base"


def test_retriever_leave_policy():
    retriever = get_retriever()
    query = "How many annual leave days do I get?"
    results = retriever.search(query, k=3)
    
    assert len(results) > 0
    top_result = results[0]
    assert top_result["source"] == "leave_policy.md", f"Expected leave_policy.md, got {top_result['source']}"
    assert top_result["score"] >= MIN_SCORE, f"Score {top_result['score']} should be >= {MIN_SCORE}"


def test_retriever_out_of_scope_score():
    retriever = get_retriever()
    query = "What is the capital of France?"
    results = retriever.search(query, k=1)
    
    # Best score for completely irrelevant query should be lower than threshold
    best_score = results[0]["score"] if results else 0.0
    assert best_score < MIN_SCORE, f"Irrelevant query score {best_score} should be < {MIN_SCORE}"


def test_bm25_and_hybrid_modes_find_leave_policy():
    retriever = get_retriever()
    for mode in ("bm25", "hybrid"):
        top = retriever.search("How many annual leave days do I get?", k=1, mode=mode)[0]
        assert top["source"] == "leave_policy.md", mode


def test_heading_context_helps_interview_question():
    # The word "interview" is in the section heading; indexing headings puts the right file first.
    top = get_retriever().search("What are the interview stages?", k=1)[0]
    assert top["source"] == "recruitment_process.md"


def test_out_of_scope_flag():
    retriever = get_retriever()
    assert retriever.retrieve("What is the capital of France?").in_scope is False
    assert retriever.retrieve("How long is probation?").in_scope is True


def test_sus_score_formula():
    from app.database import sus_score
    assert sus_score([5, 1] * 5) == 100.0
    assert sus_score([1, 5] * 5) == 0.0
    assert sus_score([3] * 10) == 50.0
