
import asyncio

import httpx
import pytest

from app.services.rag.release_note_fetcher import (
    ReleaseNoteFetchError,
    parse_github_repository,
    fetch_github_release_notes,
)


def test_parse_github_repository():
    assert parse_github_repository(
        "https://github.com/pallets/flask"
    ) == ("pallets", "flask")


def test_parse_github_repository_with_git_suffix():
    assert parse_github_repository(
        "https://github.com/pallets/flask.git"
    ) == ("pallets", "flask")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://example.com/user/repo",
        "https://github.com/user",
        "https://github.com/user/repo/extra",
        "javascript:alert(1)",
        "https://user:password@github.com/user/repo",
        "https://github.com:8443/user/repo",
    ],
)
def test_rejects_invalid_repository_urls(url):
    with pytest.raises(ValueError):
        parse_github_repository(url)


def sample_releases():
    return [
        {
            "tag_name": "v2.0.0",
            "name": "Version 2.0.0",
            "body": "Removed deprecated authentication API.",
            "html_url": "https://github.com/example/project/releases/tag/v2.0.0",
            "published_at": "2026-01-01T10:00:00Z",
            "draft": False,
            "prerelease": False,
        },
        {
            "tag_name": "v1.0.0",
            "name": "Initial release",
            "body": "Initial release notes.",
            "html_url": "https://github.com/example/project/releases/tag/v1.0.0",
            "published_at": "2025-01-01T10:00:00Z",
            "draft": False,
            "prerelease": False,
        },
        {
            "tag_name": "v3.0.0",
            "name": "Draft release",
            "body": "Not published.",
            "html_url": "https://github.com/example/project/releases/tag/v3.0.0",
            "draft": True,
            "prerelease": False,
        },
    ]


def make_client(payload, status_code=200, headers=None):
    def handler(request):
        return httpx.Response(
            status_code,
            json=payload,
            headers=headers or {"content-type": "application/json"},
            request=request,
        )

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_fetch_github_release_notes():
    async def run():
        async with make_client(sample_releases()) as client:
            return await fetch_github_release_notes(
                "https://github.com/example/project",
                client=client,
            )

    result = asyncio.run(run())

    assert len(result) == 2
    assert result[0]["version"] == "v2.0.0"
    assert "authentication API" in result[0]["content"]
    assert result[0]["source_url"].startswith("https://github.com/")

def test_fetch_respects_max_releases():
    async def run():
        requested_params = {}

        def handler(request):
            requested_params.update(dict(request.url.params))
            return httpx.Response(
                200,
                json=sample_releases(),
                headers={"content-type": "application/json"},
                request=request,
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as client:
            result = await fetch_github_release_notes(
                "https://github.com/example/project",
                client=client,
                max_releases=1,
            )

        return result, requested_params

    result, params = asyncio.run(run())

    assert params["per_page"] == "1"

def test_fetch_rejects_invalid_max_releases():
    with pytest.raises(ValueError):
        asyncio.run(
            fetch_github_release_notes(
                "https://github.com/example/project",
                max_releases=0,
            )
        )


def test_fetch_handles_missing_repository():
    async def run():
        async with make_client([], status_code=404) as client:
            return await fetch_github_release_notes(
                "https://github.com/example/project",
                client=client,
            )

    with pytest.raises(ReleaseNoteFetchError):
        asyncio.run(run())


def test_fetch_rejects_invalid_response_content_type():
    async def run():
        async with make_client(
            [],
            headers={"content-type": "text/html"},
        ) as client:
            return await fetch_github_release_notes(
                "https://github.com/example/project",
                client=client,
            )

    with pytest.raises(ReleaseNoteFetchError):
        asyncio.run(run())


def test_fetch_rejects_invalid_json():
    async def run():
        def handler(request):
            return httpx.Response(
                200,
                content=b"not json",
                headers={"content-type": "application/json"},
                request=request,
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as client:
            return await fetch_github_release_notes(
                "https://github.com/example/project",
                client=client,
            )

    with pytest.raises(ReleaseNoteFetchError):
        asyncio.run(run())
