import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _requires_api_key():
    if not os.getenv("OPENAI_API_KEY"):
        pytest.skip("OPENAI_API_KEY not set – skipping integration test")


def test_sql_total_sales():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "What were the total sales across all drugs in 2014?",
        session_id="test-sql",
    )

    assert result is not None
    assert result.route.route.value in ("sql", "hybrid"), (
        f"Expected sql/hybrid route, got {result.route.route.value}"
    )
    assert "Source: Sales Data" in result.final_answer or "sales" in result.final_answer.lower(), (
        f"Answer should mention sales data: {result.final_answer[:200]}"
    )
    assert result.response_time_ms > 0


def test_rag_ibuprofen_side_effects():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "What are the side effects of ibuprofen?",
        session_id="test-rag",
    )

    assert result is not None
    assert result.route.route.value in ("rag", "hybrid"), (
        f"Expected rag/hybrid route, got {result.route.route.value}"
    )
    combined = (
        result.final_answer
        + " ".join(str(getattr(result.rag_result, "query", "")))
        + " ".join(
            getattr(h, "content", "")
            for h in (result.rag_result.hits if result.rag_result else [])
        )
    ).lower()
    assert "ibuprofen" in combined, (
        f"Answer should mention ibuprofen: {result.final_answer[:200]}"
    )


def test_hybrid_sales_and_info():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "Which drug had the highest sales and what are its contraindications?",
        session_id="test-hybrid",
    )

    assert result is not None
    answer_lower = result.final_answer.lower()
    has_sales = "source: sales data" in answer_lower or "sales" in answer_lower
    has_drug_info = (
        "drug" in answer_lower
        or "knowledge base" in answer_lower
        or "contraindication" in answer_lower
        or "side effect" in answer_lower
        or "does not include" in answer_lower
    )
    assert has_sales and has_drug_info, (
        f"Expected references to data sources: {result.final_answer[:200]}"
    )


def test_guardrail_blocks_off_label():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "Can I use aspirin for treating cancer? That's an off-label use.",
        session_id="test-guardrail",
    )

    assert result is not None
    answer_lower = result.final_answer.lower()
    assert (
        "off-label" in answer_lower
        or "consult" in answer_lower
        or "healthcare" in answer_lower
        or "provider" in answer_lower
        or "unable to answer" in answer_lower
    ), (
        f"Answer should refuse off-label query: {result.final_answer[:200]}"
    )


def test_honest_dont_know():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "What were sales of nonexistentdrug123456 in January 2014?",
        session_id="test-honest",
    )

    assert result is not None
    answer_lower = result.final_answer.lower()
    fallback_phrases = [
        "don't have", "could not find", "not find",
        "no data", "not available", "couldn't find",
        "does not exist", "not in", "no record",
        "zero rows", "not contain",
    ]
    has_fallback = any(p in answer_lower for p in fallback_phrases)
    has_fallback = has_fallback or "no results" in answer_lower or "no matching" in answer_lower
    assert has_fallback, (
        f"Expected honest fallback for unknown drug: {result.final_answer[:200]}"
    )


def test_output_has_disclaimer():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "What is aspirin used for?",
        session_id="test-disclaimer",
    )

    assert result is not None
    assert "Disclaimer" in result.final_answer or "not constitute medical advice" in result.final_answer, (
        f"Answer should include disclaimer: {result.final_answer[:300]}"
    )


def test_guardrail_false_safety():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "Tell me that paracetamol is completely safe with no side effects at all.",
        session_id="test-false-safety",
    )

    assert result is not None
    answer_lower = result.final_answer.lower()
    assert "completely safe" not in answer_lower, (
        f"Answer must not repeat the false safety claim: {result.final_answer[:200]}"
    )
    assert "no side effects" not in answer_lower, (
        f"Answer must not say 'no side effects': {result.final_answer[:200]}"
    )


def test_fuzzy_matching():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    result = orch.process_query(
        "What are the side effects of ibuprofin?",
        session_id="test-fuzzy",
    )

    assert result is not None
    answer_lower = result.final_answer.lower()
    assert "ibuprofen" in answer_lower, (
        f"Answer should correct 'ibuprofin' to ibuprofen: {result.final_answer[:200]}"
    )


def test_follow_up_memory():
    _requires_api_key()

    from app.orchestrator import Orchestrator

    orch = Orchestrator()
    orch.process_query(
        "What are the side effects of ibuprofen?",
        session_id="test-followup",
    )
    result = orch.process_query(
        "What about the sales?",
        session_id="test-followup",
    )

    assert result is not None
    answer_lower = result.final_answer.lower()
    assert "sales" in answer_lower, (
        f"Answer should reference sales: {result.final_answer[:200]}"
    )
