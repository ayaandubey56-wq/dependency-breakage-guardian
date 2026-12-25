
import asyncio

import pytest

from app.services.rag import ingestion_service as ingestion
from app.services.rag.document_processor import DocumentChunk
from app.services.rag.release_note_fetcher import ReleaseNoteFetchError


def sample_source_result():
    return {
        "package_name": "sample-package",
        "latest_version": "2.0.0",
        "github_repositories": [
            "https://github.com/example/sample-package",
        ],
        "sources": [],
    }


def sample_release():
    return {
        "version": "v2.0.0",
        "title": "Version 2.0.0",
        "content": "Removed the deprecated authentication API.",
        "source_url": (
            "https://github.com/example/sample-package/"
            "releases/tag/v2.0.0"
        ),
        "published_at": "2026-01-01T10:00:00Z",
        "prerelease": False,
    }


def test_ingestion_pipeline_success(monkeypatch):
    async def fake_discover(package_name, *, client=None):
        return sample_source_result()

    async def fake_fetch(
        repository_url,
        *,
        client=None,
        max_releases=10,
    ):
        return [sample_release()]

    stored_chunks = []

    def fake_store(chunks):
        stored_chunks.extend(chunks)
        return len(chunks)

    monkeypatch.setattr(
        ingestion,
        "discover_pypi_sources",
        fake_discover,
    )
    monkeypatch.setattr(
        ingestion,
        "fetch_github_release_notes",
        fake_fetch,
    )
    monkeypatch.setattr(
        ingestion,
        "store_documents",
        fake_store,
    )

    result = asyncio.run(
        ingestion.ingest_package_release_notes("sample-package")
    )

    assert result["status"] == "completed"
    assert result["repositories_discovered"] == 1
    assert result["repositories_processed"] == 1
    assert result["releases_fetched"] == 1
    assert result["chunks_created"] > 0
    assert result["documents_stored"] == len(stored_chunks)

    assert all(
        isinstance(chunk, DocumentChunk)
        for chunk in stored_chunks
    )


def test_ingestion_handles_no_github_sources(monkeypatch):
    async def fake_discover(package_name, *, client=None):
        result = sample_source_result()
        result["github_repositories"] = []
        return result

    def unexpected_store(chunks):
        pytest.fail("Storage should not run without documents.")

    monkeypatch.setattr(
        ingestion,
        "discover_pypi_sources",
        fake_discover,
    )
    monkeypatch.setattr(
        ingestion,
        "store_documents",
        unexpected_store,
    )

    result = asyncio.run(
        ingestion.ingest_package_release_notes("sample-package")
    )

    assert result["status"] == "no_github_sources"
    assert result["chunks_created"] == 0
    assert result["documents_stored"] == 0


def test_ingestion_handles_empty_release_notes(monkeypatch):
    async def fake_discover(package_name, *, client=None):
        return sample_source_result()

    async def fake_fetch(
        repository_url,
        *,
        client=None,
        max_releases=10,
    ):
        return []

    monkeypatch.setattr(
        ingestion,
        "discover_pypi_sources",
        fake_discover,
    )
    monkeypatch.setattr(
        ingestion,
        "fetch_github_release_notes",
        fake_fetch,
    )

    result = asyncio.run(
        ingestion.ingest_package_release_notes("sample-package")
    )

    assert result["status"] == "no_release_notes"
    assert result["releases_fetched"] == 0
    assert result["documents_stored"] == 0


def test_ingestion_records_repository_failure(monkeypatch):
    async def fake_discover(package_name, *, client=None):
        return sample_source_result()

    async def fake_fetch(
        repository_url,
        *,
        client=None,
        max_releases=10,
    ):
        raise ReleaseNoteFetchError("GitHub unavailable")

    monkeypatch.setattr(
        ingestion,
        "discover_pypi_sources",
        fake_discover,
    )
    monkeypatch.setattr(
        ingestion,
        "fetch_github_release_notes",
        fake_fetch,
    )

    result = asyncio.run(
        ingestion.ingest_package_release_notes("sample-package")
    )

    assert result["status"] == "failed"
    assert len(result["errors"]) == 1
    assert result["errors"][0]["error"] == "GitHub unavailable"


def test_ingestion_validates_package_name():
    with pytest.raises(ValueError):
        asyncio.run(
            ingestion.ingest_package_release_notes(" ")
        )


@pytest.mark.parametrize(
    "value",
    [0, -1, 6, True, 1.5],
)
def test_ingestion_validates_max_repositories(value):
    with pytest.raises(ValueError):
        asyncio.run(
            ingestion.ingest_package_release_notes(
                "sample-package",
                max_repositories=value,
            )
        )


@pytest.mark.parametrize(
    "value",
    [0, -1, 21, True, 1.5],
)
def test_ingestion_validates_max_releases(value):
    with pytest.raises(ValueError):
        asyncio.run(
            ingestion.ingest_package_release_notes(
                "sample-package",
                max_releases_per_repository=value,
            )
        )
