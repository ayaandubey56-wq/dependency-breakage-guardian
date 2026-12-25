import pytest

from app.schemas import (
    BreakageExplanationRequest,
    BreakageFinding,
)

from app.services.ai.evidence_classifier import (
    DIRECT_SUPPORT,
    RELATED_CONTEXT,
    NO_SUPPORT,
    classify_evidence,
)


@pytest.fixture
def request_data():
    return BreakageExplanationRequest(
        package_name="httpx",
        current_version="0.27.0",
        target_version="0.28.0",
        python_version="3.11",
        findings=[
            BreakageFinding(
                finding_type="dependency_removed",
                package="sniffio",
                description="Dependency declaration for sniffio was removed.",
            )
        ],
    )


def make_document(
    package_name="httpx",
    version="0.28.0",
    content="HTTPX release notes.",
):
    return {
        "package_name": package_name,
        "version": version,
        "source_url": "https://example.com/release",
        "content": content,
        "similarity": 0.8,
    }


def test_explicit_dependency_removal_is_direct_support(request_data):
    evidence = [
        make_document(
            content="The sniffio dependency was removed."
        )
    ]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == DIRECT_SUPPORT


def test_unrelated_release_notes_are_related_context(request_data):
    evidence = [
        make_document(
            content="The deprecated app argument was removed."
        )
    ]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == RELATED_CONTEXT


def test_dependency_mention_without_removal_is_related_context(request_data):
    evidence = [
        make_document(
            content="HTTPX previously depended on sniffio."
        )
    ]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == RELATED_CONTEXT


def test_unrelated_removal_is_not_direct_support(request_data):
    evidence = [
        make_document(
            content=(
                "The sniffio package is used by applications. "
                "The deprecated app argument was removed."
            )
        )
    ]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == RELATED_CONTEXT


def test_different_package_is_no_support(request_data):
    evidence = [
        make_document(
            package_name="requests",
            content="The sniffio dependency was removed.",
        )
    ]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == NO_SUPPORT


def test_version_outside_range_is_no_support(request_data):
    evidence = [
        make_document(
            version="0.29.0",
            content="The sniffio dependency was removed.",
        )
    ]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == NO_SUPPORT


def test_empty_content_is_no_support(request_data):
    evidence = [make_document(content="")]

    result = classify_evidence(request_data, evidence)

    assert result[0]["support_by_finding"][0]["classification"] == NO_SUPPORT


def test_multiple_documents_are_classified_independently(request_data):
    evidence = [
        make_document(content="The sniffio dependency was removed."),
        make_document(content="The deprecated app argument was removed."),
    ]

    result = classify_evidence(request_data, evidence)

    classifications = [
        item["support_by_finding"][0]["classification"]
        for item in result
    ]

    assert classifications == [
        DIRECT_SUPPORT,
        RELATED_CONTEXT,
    ]


def test_invalid_evidence_list_raises_error(request_data):
    with pytest.raises(ValueError):
        classify_evidence(request_data, None)