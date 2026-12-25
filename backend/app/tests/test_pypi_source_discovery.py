
import asyncio

import pytest

from app.services.rag import pypi_source_discovery as discovery
from app.services.package_metadata import MetadataFetchError


def sample_metadata():
    return {
        "info": {
            "name": "sample-package",
            "version": "2.0.0",
            "home_page": "https://example.com/",
            "project_urls": {
                "Source": "https://github.com/example/sample-package",
                "Documentation": "https://docs.example.com/",
                "Changelog": "https://example.com/changelog",
            },
        }
    }


def test_extract_project_sources():
    result = discovery.extract_project_sources(sample_metadata())

    assert result["package_name"] == "sample-package"
    assert result["latest_version"] == "2.0.0"

    assert len(result["sources"]) == 4

    assert (
        "https://github.com/example/sample-package"
        in result["github_repositories"]
    )


def test_classifies_documentation():
    result = discovery.extract_project_sources(sample_metadata())

    documentation = [
        source for source in result["sources"]
        if source["source_type"] == "documentation"
    ]

    assert len(documentation) == 1
    assert documentation[0]["url"] == "https://docs.example.com"


def test_classifies_release_notes():
    result = discovery.extract_project_sources(sample_metadata())

    release_notes = [
        source for source in result["sources"]
        if source["source_type"] == "release_notes"
    ]

    assert len(release_notes) == 1


def test_removes_duplicate_urls():
    metadata = sample_metadata()
    metadata["info"]["project_urls"]["Docs"] = (
        "https://docs.example.com"
    )

    result = discovery.extract_project_sources(metadata)

    urls = [source["url"] for source in result["sources"]]

    assert urls.count("https://docs.example.com") == 1


def test_ignores_invalid_urls():
    metadata = sample_metadata()
    metadata["info"]["home_page"] = None
    metadata["info"]["project_urls"] = {
        "Invalid": "not-a-url",
        "Valid": "https://example.com/docs",
    }

    result = discovery.extract_project_sources(metadata)

    assert len(result["sources"]) == 1
    assert result["sources"][0]["url"] == "https://example.com/docs"



def test_ignores_invalid_urls():
    metadata = sample_metadata()
    metadata["info"]["home_page"] = None
    metadata["info"]["project_urls"] = {
        "Invalid": "not-a-url",
        "Valid": "https://example.com/docs",
    }

    result = discovery.extract_project_sources(metadata)

    assert len(result["sources"]) == 1


def test_rejects_invalid_metadata():
    with pytest.raises(ValueError):
        discovery.extract_project_sources("invalid")


def test_rejects_missing_package_name():
    metadata = sample_metadata()
    metadata["info"]["name"] = ""

    with pytest.raises(MetadataFetchError):
        discovery.extract_project_sources(metadata)


def test_rejects_invalid_project_urls():
    metadata = sample_metadata()
    metadata["info"]["project_urls"] = "not-a-dictionary"

    with pytest.raises(MetadataFetchError):
        discovery.extract_project_sources(metadata)


def test_homepage_is_not_duplicated():
    metadata = sample_metadata()
    metadata["info"]["project_urls"]["Homepage"] = (
        "https://example.com"
    )

    result = discovery.extract_project_sources(metadata)

    urls = [source["url"] for source in result["sources"]]

    assert urls.count("https://example.com") == 1


def test_discover_pypi_sources(monkeypatch):
    async def fake_fetch_package_metadata(package_name, *, client=None):
        assert package_name == "sample-package"
        return sample_metadata()

    monkeypatch.setattr(
        discovery,
        "fetch_package_metadata",
        fake_fetch_package_metadata,
    )

    result = asyncio.run(
        discovery.discover_pypi_sources("sample-package")
    )

    assert result["package_name"] == "sample-package"
    assert len(result["sources"]) == 4


def test_discovery_rejects_empty_package_name():
    with pytest.raises(ValueError):
        asyncio.run(discovery.discover_pypi_sources(" "))
