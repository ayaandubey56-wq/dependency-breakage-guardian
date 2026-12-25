
import pytest

from app.schemas import (
    BreakageExplanationRequest,
    BreakageFinding,
)
from app.services.rag import evidence_retriever


@pytest.fixture
def sample_request():
    return BreakageExplanationRequest(
        package_name="httpx",
        current_version="0.27.0",
        target_version="0.28.0",
        python_version="3.12",
        findings=[
            BreakageFinding(
                finding_type="removed_api",
                description="A deprecated argument was removed.",
                evidence="The proxies argument is no longer supported.",
            )
        ],
    )


def make_document(version, similarity=0.85, content=None):
    return {
        "package_name": "httpx",
        "version": version,
        "source_url": f"https://example.com/releases/{version}",
        "content": content or f"Release notes for {version}",
        "similarity": similarity,
    }


def test_build_retrieval_query(sample_request):
    query = evidence_retriever.build_retrieval_query(sample_request)

    assert "httpx" in query
    assert "0.27.0" in query
    assert "0.28.0" in query
    assert "3.12" in query
    assert "removed_api" in query
    assert "proxies" in query


def test_retrieve_breakage_evidence(sample_request, monkeypatch):
    def fake_search_documents(query, *, top_k, package_name):
        assert "httpx" in query
        assert package_name == "httpx"
        assert top_k == 25

        return [make_document("0.28.0")]

    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        fake_search_documents,
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert len(evidence) == 1
    assert evidence[0]["version"] == "0.28.0"
    assert evidence[0]["similarity"] == 0.85


def test_filters_low_similarity(sample_request, monkeypatch):
    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        lambda *args, **kwargs: [
            make_document("0.28.0", similarity=0.10)
        ],
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert evidence == []


def test_includes_versions_inside_upgrade_range(
    sample_request, monkeypatch
):
    documents = [
        make_document("0.27.0"),
        make_document("0.27.1"),
        make_document("0.28.0"),
    ]

    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        lambda *args, **kwargs: documents,
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert [item["version"] for item in evidence] == [
        "0.27.0",
        "0.27.1",
        "0.28.0",
    ]


def test_excludes_versions_outside_upgrade_range(
    sample_request, monkeypatch
):
    documents = [
        make_document("0.25.0"),
        make_document("0.27.0"),
        make_document("0.28.0"),
        make_document("0.29.0"),
    ]

    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        lambda *args, **kwargs: documents,
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert [item["version"] for item in evidence] == [
        "0.27.0",
        "0.28.0",
    ]


def test_skips_invalid_version_metadata(
    sample_request, monkeypatch
):
    documents = [
        make_document("invalid-version"),
        make_document("0.28.0"),
    ]

    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        lambda *args, **kwargs: documents,
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert len(evidence) == 1
    assert evidence[0]["version"] == "0.28.0"


def test_skips_documents_from_other_packages(
    sample_request, monkeypatch
):
    document = make_document("0.28.0")
    document["package_name"] = "requests"

    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        lambda *args, **kwargs: [document],
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert evidence == []


def test_rejects_invalid_request():
    with pytest.raises(ValueError):
        evidence_retriever.retrieve_breakage_evidence(
            {"package_name": "httpx"}
        )


@pytest.mark.parametrize("top_k", [0, -1, True, 1.5])
def test_rejects_invalid_top_k(sample_request, top_k):
    with pytest.raises(ValueError):
        evidence_retriever.retrieve_breakage_evidence(
            sample_request,
            top_k=top_k,
        )


def test_rejects_invalid_version_range(sample_request, monkeypatch):
    sample_request.target_version = "0.26.0"

    with pytest.raises(ValueError):
        evidence_retriever.retrieve_breakage_evidence(
            sample_request
        )


def test_respects_evidence_character_limit(
    sample_request, monkeypatch
):
    monkeypatch.setattr(
        evidence_retriever,
        "search_documents",
        lambda *args, **kwargs: [
            make_document("0.28.0", content="A" * 10000)
        ],
    )

    evidence = evidence_retriever.retrieve_breakage_evidence(
        sample_request
    )

    assert len(evidence) == 1
    assert len(evidence[0]["content"]) == (
        evidence_retriever.MAX_EVIDENCE_CHARS
    )
