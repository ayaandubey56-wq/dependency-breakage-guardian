
import httpx

from app.services.rag.pypi_source_discovery import (
    discover_pypi_sources,
)
from app.services.rag.release_note_fetcher import (
    fetch_github_release_notes,
    ReleaseNoteFetchError,
)
from app.services.rag.document_processor import (
    process_release_document,
)
from app.services.rag.document_storage import store_documents


async def ingest_package_release_notes(
    package_name: str,
    *,
    client: httpx.AsyncClient | None = None,
    max_repositories: int = 3,
    max_releases_per_repository: int = 10,
) -> dict:
    """
    Discover GitHub sources, fetch release notes, process documents,
    and store their embeddings in PostgreSQL.

    Individual repository failures are recorded without preventing
    ingestion from other discovered repositories.
    """

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package name must be a non-empty string.")

    if (
        not isinstance(max_repositories, int)
        or isinstance(max_repositories, bool)
        or not 1 <= max_repositories <= 5
    ):
        raise ValueError("max_repositories must be between 1 and 5.")

    if (
        not isinstance(max_releases_per_repository, int)
        or isinstance(max_releases_per_repository, bool)
        or not 1 <= max_releases_per_repository <= 20
    ):
        raise ValueError(
            "max_releases_per_repository must be between 1 and 20."
        )

    # Step 1: Discover package sources through PyPI.
    source_result = await discover_pypi_sources(
        package_name.strip(),
        client=client,
    )

    discovered_repositories = source_result["github_repositories"]

    # Remove duplicate repositories while preserving their order.
    repositories = list(dict.fromkeys(discovered_repositories))
    repositories = repositories[:max_repositories]

    if not repositories:
        return {
            "package_name": source_result["package_name"],
            "latest_version": source_result["latest_version"],
            "repositories_discovered": 0,
            "repositories_processed": 0,
            "releases_fetched": 0,
            "chunks_created": 0,
            "documents_stored": 0,
            "errors": [],
            "status": "no_github_sources",
        }

    all_chunks = []
    errors = []
    repositories_processed = 0
    releases_fetched = 0

    # Step 2: Fetch release notes from discovered repositories.
    for repository_url in repositories:
        try:
            releases = await fetch_github_release_notes(
                repository_url,
                client=client,
                max_releases=max_releases_per_repository,
            )

            repositories_processed += 1
            releases_fetched += len(releases)

            # Step 3: Clean and split each release note.
            for release in releases:
                document_text = (
                    f"Release: {release['title']}\n\n"
                    f"Version: {release['version']}\n\n"
                    f"Published: {release.get('published_at') or 'Unknown'}\n\n"
                    f"{release['content']}"
                )

                chunks = process_release_document(
                    document_text,
                    package_name=source_result["package_name"],
                    version=release["version"],
                    source_url=release["source_url"],
                )

                all_chunks.extend(chunks)

        except ReleaseNoteFetchError as exc:
            errors.append(
                {
                    "repository": repository_url,
                    "error": str(exc),
                }
            )

    # Step 4: Generate embeddings and store chunks.
    documents_stored = store_documents(all_chunks) if all_chunks else 0

    if all_chunks and errors:
        status = "partially_completed"
    elif all_chunks:
        status = "completed"
    elif errors:
        status = "failed"
    else:
        status = "no_release_notes"

    return {
        "package_name": source_result["package_name"],
        "latest_version": source_result["latest_version"],
        "repositories_discovered": len(repositories),
        "repositories_processed": repositories_processed,
        "releases_fetched": releases_fetched,
        "chunks_created": len(all_chunks),
        "documents_stored": documents_stored,
        "errors": errors,
        "status": status,
    }
