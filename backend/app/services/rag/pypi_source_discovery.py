
from urllib.parse import urlsplit, urlunsplit

from app.services.package_metadata import (
    fetch_package_metadata,
    MetadataFetchError,
)


def _normalize_source_url(url: str) -> str | None:
    """Accept valid HTTP(S) URLs and normalize them."""

    if not isinstance(url, str) or not url.strip():
        return None

    try:
        parsed = urlsplit(url.strip())

        if parsed.scheme.lower() not in {"http", "https"}:
            return None

        if not parsed.hostname:
            return None

        if parsed.username is not None or parsed.password is not None:
            return None

        port = parsed.port
        hostname = parsed.hostname.lower()

        netloc = hostname
        if port is not None:
            netloc = f"{hostname}:{port}"

        return urlunsplit(
            (
                parsed.scheme.lower(),
                netloc,
                parsed.path.rstrip("/"),
                parsed.query,
                "",
            )
        )

    except ValueError:
        return None


def _github_repository_root(url: str) -> str | None:
    """Extract the root repository URL from a GitHub URL."""

    try:
        parsed = urlsplit(url)

        if parsed.hostname != "github.com":
            return None

        if parsed.username is not None or parsed.password is not None:
            return None

        if parsed.port is not None:
            return None

        parts = [part for part in parsed.path.split("/") if part]

        if len(parts) < 2:
            return None

        owner, repository = parts[0], parts[1]

        reserved = {
            "topics", "collections", "orgs", "users",
            "marketplace", "settings", "sponsors",
        }

        if owner.lower() in reserved:
            return None

        if (
            not owner
            or not repository
            or any(char in owner + repository for char in "\\?#")
        ):
            return None

        if repository.endswith(".git"):
            repository = repository[:-4]

        if not repository:
            return None

        return f"https://github.com/{owner}/{repository}"

    except ValueError:
        return None


def _classify_source(label: str, url: str) -> str:
    """Classify a discovered project URL."""

    normalized_label = label.lower()

    if "changelog" in normalized_label or "release" in normalized_label:
        return "release_notes"

    if "doc" in normalized_label:
        return "documentation"

    if "home" in normalized_label:
        return "homepage"

    if _github_repository_root(url):
        return "github_repository"

    return "project"


def extract_project_sources(metadata: dict) -> dict:
    """
    Extract candidate documentation and repository URLs
    from PyPI package metadata.
    """

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a dictionary.")

    info = metadata.get("info")

    if not isinstance(info, dict):
        raise MetadataFetchError(
            "PyPI metadata does not contain a valid info object."
        )

    package_name = info.get("name")
    version = info.get("version")

    if not isinstance(package_name, str) or not package_name.strip():
        raise MetadataFetchError("Package name is missing from PyPI metadata.")

    if not isinstance(version, str) or not version.strip():
        raise MetadataFetchError("Package version is missing from PyPI metadata.")

    project_urls = info.get("project_urls") or {}

    if not isinstance(project_urls, dict):
        raise MetadataFetchError("PyPI project_urls must be a dictionary.")

    candidates = list(project_urls.items())

    homepage = info.get("home_page")
    if homepage:
        candidates.append(("Homepage", homepage))

    sources = []
    seen_urls = set()
    seen_repositories = set()
    github_repositories = []

    for label, raw_url in candidates:
        if not isinstance(label, str):
            continue

        normalized_url = _normalize_source_url(raw_url)

        if normalized_url is None or normalized_url in seen_urls:
            continue

        seen_urls.add(normalized_url)

        source_type = _classify_source(label, normalized_url)

        sources.append(
            {
                "label": label.strip(),
                "url": normalized_url,
                "source_type": source_type,
            }
        )

        repository_root = _github_repository_root(normalized_url)

        if repository_root and repository_root not in seen_repositories:
            seen_repositories.add(repository_root)
            github_repositories.append(repository_root)

    return {
        "package_name": package_name,
        "latest_version": version,
        "sources": sources,
        "github_repositories": github_repositories,
    }


async def discover_pypi_sources(
    package_name: str,
    *,
    client=None,
) -> dict:
    """Fetch PyPI metadata and discover candidate project sources."""

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package name must be a non-empty string.")

    metadata = await fetch_package_metadata(
        package_name.strip(),
        client=client,
    )

    return extract_project_sources(metadata)
