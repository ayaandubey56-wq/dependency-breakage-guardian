
from urllib.parse import urlsplit

import httpx


GITHUB_API_BASE = "https://api.github.com"
MAX_RESPONSE_BYTES = 2_000_000
DEFAULT_MAX_RELEASES = 10


class ReleaseNoteFetchError(Exception):
    """Raised when GitHub release notes cannot be retrieved."""


def parse_github_repository(repository_url: str) -> tuple[str, str]:
    """Extract owner and repository from a GitHub URL."""

    if not isinstance(repository_url, str) or not repository_url.strip():
        raise ValueError("Repository URL must be a non-empty string.")

    try:
        parsed = urlsplit(repository_url.strip())

        if (
            parsed.scheme.lower() not in {"http", "https"}
            or parsed.hostname != "github.com"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port is not None
        ):
            raise ValueError("Only valid github.com repository URLs are supported.")

        parts = [part for part in parsed.path.strip("/").split("/") if part]

        if len(parts) != 2:
            raise ValueError("URL must identify a GitHub owner and repository.")

        owner, repository = parts

        if repository.lower().endswith(".git"):
            repository = repository[:-4]

        if not owner or not repository:
            raise ValueError("Invalid GitHub repository URL.")

        if any(char in owner + repository for char in ("?", "#", "\\")):
            raise ValueError("Invalid GitHub repository path.")

        return owner, repository

    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Invalid GitHub repository URL.") from exc


def _validate_releases(payload) -> list[dict]:
    """Validate and normalize GitHub release API data."""

    if not isinstance(payload, list):
        raise ReleaseNoteFetchError(
            "GitHub returned an unexpected releases format."
        )

    documents = []

    for release in payload:
        if not isinstance(release, dict):
            continue

        if release.get("draft") is True:
            continue

        tag_name = release.get("tag_name")
        body = release.get("body")
        html_url = release.get("html_url")

        if not isinstance(tag_name, str) or not tag_name.strip():
            continue

        if not isinstance(body, str) or not body.strip():
            continue

        if not isinstance(html_url, str):
            continue

        try:
            parsed_url = urlsplit(html_url)

            if (
                parsed_url.scheme != "https"
                or parsed_url.hostname != "github.com"
            ):
                continue
        except ValueError:
            continue

        documents.append(
            {
                "version": tag_name.strip(),
                "title": release.get("name") or tag_name.strip(),
                "content": body.strip(),
                "source_url": html_url,
                "published_at": release.get("published_at"),
                "prerelease": release.get("prerelease", False),
            }
        )

    return documents


async def fetch_github_release_notes(
    repository_url: str,
    *,
    client: httpx.AsyncClient | None = None,
    max_releases: int = DEFAULT_MAX_RELEASES,
) -> list[dict]:
    """
    Fetch published release notes from a public GitHub repository.

    Uses the official GitHub Releases API.
    """

    if (
        not isinstance(max_releases, int)
        or isinstance(max_releases, bool)
        or not 1 <= max_releases <= 20
    ):
        raise ValueError("max_releases must be between 1 and 20.")

    owner, repository = parse_github_repository(repository_url)

    endpoint = (
        f"{GITHUB_API_BASE}/repos/{owner}/{repository}/releases"
    )

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    async def request_releases(http_client: httpx.AsyncClient):
        try:
            response = await http_client.get(
                endpoint,
                headers=headers,
                params={"per_page": max_releases},
                follow_redirects=False,
            )

            if len(response.content) > MAX_RESPONSE_BYTES:
                raise ReleaseNoteFetchError(
                    "GitHub response exceeded the allowed size."
                )

            if response.status_code == 404:
                raise ReleaseNoteFetchError(
                    "GitHub repository or releases were not found."
                )

            if response.status_code == 403:
                raise ReleaseNoteFetchError(
                    "GitHub API rate limit or access restriction reached."
                )

            response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            if "application/json" not in content_type.lower():
                raise ReleaseNoteFetchError(
                    "GitHub returned an unexpected content type."
                )

            try:
                payload = response.json()
            except ValueError as exc:
                raise ReleaseNoteFetchError(
                    "GitHub returned invalid JSON."
                ) from exc

            return _validate_releases(payload)

        except httpx.HTTPStatusError as exc:
            raise ReleaseNoteFetchError(
                f"GitHub returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx.RequestError as exc:
            raise ReleaseNoteFetchError(
                f"Could not connect to GitHub: {exc}"
            ) from exc

    if client is not None:
        return await request_releases(client)

    timeout = httpx.Timeout(10.0)

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
    ) as http_client:
        return await request_releases(http_client)
