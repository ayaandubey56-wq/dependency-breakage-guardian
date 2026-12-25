
import os

os.environ.setdefault("POSTGRES_DB", "dbg_test")
os.environ.setdefault("POSTGRES_USER", "dbg_test")
os.environ.setdefault("POSTGRES_PASSWORD", "dbg_test")
os.environ.setdefault("POSTGRES_HOST", "127.0.0.1")

import pytest

pytest.importorskip(
    "psycopg",
    reason="PostgreSQL driver is required to import the FastAPI app",
)

from app import main
from app.schemas import BreakageAnalysisRequest, BreakageExplanation


@pytest.fixture
def analysis_request():
    return BreakageAnalysisRequest(
        package_name="urllib3",
        current_version="1.26.18",
        target_version="2.0.0",
        python_version="3.11",
    )


@pytest.mark.asyncio
async def test_combined_workflow_returns_deterministic_and_ai_results(
    monkeypatch, analysis_request
):
    def fake_retrieval(ai_request):
        assert ai_request.package_name == "urllib3"
        return []

    async def fake_analysis(**kwargs):
        return {
            "package": "urllib3",
            "current_version": "1.26.18",
            "target_version": "2.0.0",
            "python_version": "3.11",
            "overall_risk": "medium",
            "finding_count": 1,
            "findings": [{
                "finding_type": "major_version_change",
                "description": "The major version changed.",
                "risk": "elevated",
            }],
            "dependency_comparison": {},
        }

    async def fake_explanation(ai_request, *, evidence=None):
        assert ai_request.package_name == "urllib3"
        assert ai_request.findings[0].finding_type == "major_version_change"
        assert evidence == []

        return BreakageExplanation(
            risk_level="medium",
            summary="Review this major upgrade.",
            explanations=[{
                "finding_type": "major_version_change",
                "explanation": "A major version change may introduce incompatibilities.",
            }],
            recommendations=["Run the test suite."],
        )

    monkeypatch.setattr(
        main, "retrieve_breakage_evidence", fake_retrieval
    )
    monkeypatch.setattr(
        main, "analyze_package_release_breakage", fake_analysis
    )
    monkeypatch.setattr(
        main, "explain_breakage", fake_explanation
    )

    result = await main.analyze_breakage(analysis_request)

    assert result["overall_risk"] == "medium"
    assert result["rag_status"] == "no_relevant_evidence"
    assert result["ai_status"] == "completed"
    assert result["ai_explanation"]["risk_level"] == "medium"


@pytest.mark.asyncio
async def test_combined_workflow_keeps_report_when_ai_fails(
    monkeypatch, analysis_request
):
    async def fake_analysis(**kwargs):
        return {
            "findings": [{
                "finding_type": "major_version_change",
                "description": "The major version changed.",
            }],
            "overall_risk": "medium",
        }

    async def fake_explanation(ai_request, *, evidence=None):
        raise RuntimeError("Simulated AI failure")

    monkeypatch.setattr(
        main,
        "retrieve_breakage_evidence",
        lambda ai_request: [],
    )
    monkeypatch.setattr(
        main, "analyze_package_release_breakage", fake_analysis
    )
    monkeypatch.setattr(
        main, "explain_breakage", fake_explanation
    )

    result = await main.analyze_breakage(analysis_request)

    assert result["overall_risk"] == "medium"
    assert len(result["findings"]) == 1
    assert result["rag_status"] == "no_relevant_evidence"
    assert result["ai_status"] == "unavailable"
    assert result["ai_explanation"] is None


@pytest.mark.asyncio
async def test_combined_workflow_skips_ai_when_no_findings(
    monkeypatch, analysis_request
):
    async def fake_analysis(**kwargs):
        return {
            "findings": [],
            "overall_risk": "low",
        }

    async def should_not_run(ai_request, *, evidence=None):
        raise AssertionError("AI should not run when there are no findings")

    monkeypatch.setattr(
        main, "analyze_package_release_breakage", fake_analysis
    )
    monkeypatch.setattr(
        main, "explain_breakage", should_not_run
    )

    result = await main.analyze_breakage(analysis_request)

    assert result["ai_status"] == "skipped_no_findings"
    assert result["rag_status"] == "skipped_no_findings"
    assert result["ai_explanation"] is None



@pytest.mark.asyncio
async def test_combined_workflow_continues_when_rag_fails(
    monkeypatch, analysis_request
):
    async def fake_analysis(**kwargs):
        return {
            "package": "urllib3",
            "current_version": "1.26.18",
            "target_version": "2.0.0",
            "overall_risk": "medium",
            "findings": [{
                "finding_type": "major_version_change",
                "description": "The major version changed.",
            }],
        }

    def failed_retrieval(ai_request):
        raise RuntimeError("Simulated database retrieval failure")

    async def fake_explanation(ai_request, *, evidence=None):
        assert evidence == []

        return BreakageExplanation(
            risk_level="medium",
            summary="Analysis completed without retrieved evidence.",
            explanations=[{
                "finding_type": "major_version_change",
                "explanation": "Review compatibility before upgrading.",
            }],
            recommendations=["Run the test suite."],
        )

    monkeypatch.setattr(
        main, "analyze_package_release_breakage", fake_analysis
    )
    monkeypatch.setattr(
        main, "retrieve_breakage_evidence", failed_retrieval
    )
    monkeypatch.setattr(
        main, "explain_breakage", fake_explanation
    )

    result = await main.analyze_breakage(analysis_request)

    assert result["overall_risk"] == "medium"
    assert len(result["findings"]) == 1
    assert result["rag_status"] == "unavailable"
    assert result["evidence"] == []
    assert result["evidence_count"] == 0
    assert result["ai_status"] == "completed"
    assert result["ai_explanation"]["risk_level"] == "medium"



@pytest.mark.asyncio
async def test_combined_workflow_preserves_evidence_when_ai_fails(
    monkeypatch, analysis_request
):
    evidence = [{
        "package_name": "urllib3",
        "version": "2.0.0",
        "source_url": "https://example.com/releases/2.0.0",
        "content": "A documented compatibility change.",
        "similarity": 0.9,
    }]

    async def fake_analysis(**kwargs):
        return {
            "overall_risk": "medium",
            "findings": [{
                "finding_type": "major_version_change",
                "description": "The major version changed.",
            }],
        }

    def fake_retrieval(ai_request):
        return evidence

    async def failed_explanation(ai_request, *, evidence=None):
        raise RuntimeError("Simulated Groq API failure")

    monkeypatch.setattr(
        main, "analyze_package_release_breakage", fake_analysis
    )
    monkeypatch.setattr(
        main, "retrieve_breakage_evidence", fake_retrieval
    )
    monkeypatch.setattr(
        main, "explain_breakage", failed_explanation
    )

    result = await main.analyze_breakage(analysis_request)

    assert result["overall_risk"] == "medium"
    assert result["rag_status"] == "completed"
    assert result["evidence"] == evidence
    assert result["evidence_count"] == 1
    assert result["ai_status"] == "unavailable"
    assert result["ai_explanation"] is None
