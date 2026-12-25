
import asyncio
import json

import pytest

from app.schemas import (
    BreakageExplanationRequest,
    BreakageExplanation,
)

from app.services.ai import breakage_explainer

from app.services.ai.breakage_explainer import (
    explain_breakage,
    BreakageExplanationError,
)


def create_request():
    return BreakageExplanationRequest(
        package_name="urllib3",
        current_version="1.26.18",
        target_version="2.0.0",
        python_version="3.11",
        findings=[
            {
                "finding_type": "major_version_change",
                "description": "The target release has a major version change.",
                "evidence": "1.26.18 -> 2.0.0",
            }
        ],
    )


def valid_ai_response():
    return json.dumps({
        "risk_level": "medium",
        "summary": "The upgrade requires compatibility checks.",
        "explanations": [
            {
                "finding_type": "major_version_change",
                "explanation": (
                    "A major upgrade may introduce incompatible changes."
                ),
            }
        ],
        "recommendations": [
            "Review the release notes.",
            "Run the test suite.",
        ],
    })


def test_explain_breakage_success(monkeypatch):
    async def mock_generate_response(**kwargs):
        return valid_ai_response()

    monkeypatch.setattr(
        breakage_explainer,
        "generate_response",
        mock_generate_response,
    )

    result = asyncio.run(
        explain_breakage(create_request())
    )

    assert isinstance(result, BreakageExplanation)
    assert result.risk_level == "medium"
    assert len(result.explanations) == 1
    assert len(result.recommendations) == 2


def test_explain_breakage_invalid_json(monkeypatch):
    async def mock_generate_response(**kwargs):
        return "This is not valid JSON."

    monkeypatch.setattr(
        breakage_explainer,
        "generate_response",
        mock_generate_response,
    )

    with pytest.raises(
        BreakageExplanationError,
        match="invalid JSON",
    ):
        asyncio.run(explain_breakage(create_request()))


def test_explain_breakage_invalid_schema(monkeypatch):
    async def mock_generate_response(**kwargs):
        return json.dumps({
            "risk_level": "extreme",
            "summary": "Some problem occurred.",
            "explanations": [],
            "recommendations": [],
        })

    monkeypatch.setattr(
        breakage_explainer,
        "generate_response",
        mock_generate_response,
    )

    with pytest.raises(
        BreakageExplanationError,
        match="expected schema",
    ):
        asyncio.run(explain_breakage(create_request()))


def test_retrieved_evidence_is_passed_to_ai(monkeypatch):
    captured = {}

    evidence = [
        {
            "package_name": "urllib3",
            "version": "2.0.0",
            "source_url": "https://example.com/releases/2.0.0",
            "content": "A documented compatibility change.",
            "similarity": 0.85,
        }
    ]

    async def mock_generate_response(**kwargs):
        captured.update(kwargs)
        return valid_ai_response()

    monkeypatch.setattr(
        breakage_explainer,
        "generate_response",
        mock_generate_response,
    )

    asyncio.run(
        explain_breakage(
            create_request(),
            evidence=evidence,
        )
    )

    payload = json.loads(captured["prompt"])

    assert payload["retrieved_evidence"] == evidence
    assert payload["analysis"]["package_name"] == "urllib3"
    assert len(payload["evidence_assessment"]) == 1

    assessment = payload["evidence_assessment"][0]

    assert assessment["support_by_finding"][0]["classification"] == (
    "related_context"
    )


def test_explain_breakage_without_evidence(monkeypatch):
    captured = {}

    async def mock_generate_response(**kwargs):
        captured.update(kwargs)
        return valid_ai_response()

    monkeypatch.setattr(
        breakage_explainer,
        "generate_response",
        mock_generate_response,
    )

    asyncio.run(
        explain_breakage(create_request())
    )

    payload = json.loads(captured["prompt"])

    assert payload["retrieved_evidence"] == []


@pytest.mark.parametrize(
    "invalid_evidence",
    [
        "invalid",
        [{"content": "Missing required fields"}],
        [{
            "package_name": "urllib3",
            "version": "2.0.0",
            "source_url": None,
            "content": "Evidence",
            "similarity": 1.5,
        }],
        [{
            "package_name": "urllib3",
            "version": "2.0.0",
            "source_url": None,
            "content": "Evidence",
            "similarity": True,
        }],
    ],
)
def test_rejects_invalid_evidence(invalid_evidence):
    with pytest.raises(ValueError):
        asyncio.run(
            explain_breakage(
                create_request(),
                evidence=invalid_evidence,
            )
        )


def test_rejects_more_than_five_evidence_documents():
    evidence = [
        {
            "package_name": "urllib3",
            "version": "2.0.0",
            "source_url": None,
            "content": "Evidence",
            "similarity": 0.8,
        }
        for _ in range(6)
    ]

    with pytest.raises(ValueError, match="maximum of 5"):
        asyncio.run(
            explain_breakage(
                create_request(),
                evidence=evidence,
            )
        )


def test_unsupported_dependency_removal_is_classified(monkeypatch):
    captured = {}

    request = BreakageExplanationRequest(
        package_name="httpx",
        current_version="0.27.0",
        target_version="0.28.0",
        python_version="3.11",
        findings=[
            {
                "finding_type": "dependency_removed",
                "package": "sniffio",
                "description": "Dependency declaration for sniffio was removed.",
            }
        ],
    )

    evidence = [
        {
            "package_name": "httpx",
            "version": "0.28.0",
            "source_url": "https://example.com/releases/0.28.0",
            "content": "The deprecated app argument was removed.",
            "similarity": 0.85,
        }
    ]

    async def mock_generate_response(**kwargs):
        captured.update(kwargs)
        return valid_ai_response()

    monkeypatch.setattr(
        breakage_explainer,
        "generate_response",
        mock_generate_response,
    )

    asyncio.run(
        explain_breakage(
            request,
            evidence=evidence,
        )
    )

    payload = json.loads(captured["prompt"])

    assessment = payload["evidence_assessment"][0]

    assert assessment["support_by_finding"][0]["classification"] == (
        "related_context"
    )

    assert payload["retrieved_evidence"] == evidence




@pytest.mark.parametrize(
    "field,value,expected_error",
    [
        ("similarity", -0.1, "similarity must be between 0 and 1"),
        ("content", 12345, "content must be a string"),
        ("package_name", 123, "package name must be a string"),
        ("version", 280, "version must be a string"),
        ("source_url", 12345, "source URL must be a string or None"),
    ],
)
def test_rejects_invalid_evidence_field_types(
    field,
    value,
    expected_error,
):
    evidence = {
        "package_name": "urllib3",
        "version": "2.0.0",
        "source_url": "https://example.com/releases/2.0.0",
        "content": "Release information.",
        "similarity": 0.85,
    }

    evidence[field] = value

    with pytest.raises(ValueError, match=expected_error):
        breakage_explainer._build_explanation_prompt(
            create_request(),
            [evidence],
        )
