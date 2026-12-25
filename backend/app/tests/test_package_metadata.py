
import asyncio
from app.services.package_metadata import extract_available_versions
import httpx
import pytest
from app.services.package_metadata import (
    fetch_release_metadata_for_versions,
)

from app.services.package_metadata import discover_compatible_releases

from app.services.package_metadata import (
    fetch_package_metadata,
    extract_package_details,
    PackageNotFoundError,
    MetadataFetchError,
    fetch_package_release_metadata,
    ReleaseNotFoundError,
)
from app.services.package_metadata import (
    extract_requires_python,
    is_python_version_compatible,
    filter_versions_by_python,
)


def test_fetch_package_metadata_success():
    def handler(request):
        assert request.url.path == "/pypi/fastapi/json"

        return httpx.Response(
            200,
            json={
                "info": {
                    "name": "fastapi",
                    "version": "0.115.0",
                    "requires_python": ">=3.8",
                    "requires_dist": [
                        "pydantic>=2.7.0"
                    ],
                }
            },
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(
            transport=transport
        ) as client:
            metadata = await fetch_package_metadata(
                "fastapi",
                client=client,
            )

        assert metadata["info"]["name"] == "fastapi"
        assert metadata["info"]["version"] == "0.115.0"

    asyncio.run(run_test())


def test_package_not_found():
    def handler(request):
        return httpx.Response(404)

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(
            transport=transport
        ) as client:
            with pytest.raises(PackageNotFoundError):
                await fetch_package_metadata(
                    "unknown-package",
                    client=client,
                )

    asyncio.run(run_test())


def test_invalid_metadata_format():
    def handler(request):
        return httpx.Response(
            200,
            json={"unexpected": "data"},
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(
            transport=transport
        ) as client:
            with pytest.raises(MetadataFetchError):
                await fetch_package_metadata(
                    "fastapi",
                    client=client,
                )

    asyncio.run(run_test())


def test_empty_package_name():
    with pytest.raises(ValueError):
        asyncio.run(
            fetch_package_metadata("")
        )




from app.services.package_metadata import extract_package_details


def test_extract_package_details():
    metadata = {
        "info": {
            "name": "fastapi",
            "version": "0.115.0",
            "requires_python": ">=3.8",
            "requires_dist": [
                "pydantic>=2.7.0",
                "starlette>=0.40.0",
            ],
        }
    }

    result = extract_package_details(metadata)

    assert result["name"] == "fastapi"
    assert result["latest_version"] == "0.115.0"
    assert result["requires_python"] == ">=3.8"
    assert len(result["dependencies"]) == 2


def test_extract_package_details_without_dependencies():
    metadata = {
        "info": {
            "name": "example-package",
            "version": "1.0.0",
            "requires_python": None,
            "requires_dist": None,
        }
    }

    result = extract_package_details(metadata)

    assert result["dependencies"] == []
    assert result["requires_python"] is None


def test_extract_package_details_invalid_metadata():
    with pytest.raises(ValueError):
        extract_package_details({})


def test_extract_package_details_missing_name():
    metadata = {
        "info": {
            "version": "1.0.0",
        }
    }

    with pytest.raises(ValueError):
        extract_package_details(metadata)




def test_fetch_specific_package_release():
    def handler(request):
        assert request.url.path == "/pypi/requests/2.31.0/json"

        return httpx.Response(
            200,
            json={
                "info": {
                    "name": "requests",
                    "version": "2.31.0",
                    "requires_dist": ["urllib3>=1.21.1"],
                }
            },
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(transport=transport) as client:
            return await fetch_package_release_metadata(
                "requests",
                "2.31.0",
                client=client,
            )

    result = asyncio.run(run_test())

    assert result["info"]["name"] == "requests"
    assert result["info"]["version"] == "2.31.0"


def test_release_not_found():
    async def run_test():
        transport = httpx.MockTransport(
            lambda request: httpx.Response(404)
        )

        async with httpx.AsyncClient(transport=transport) as client:
            return await fetch_package_release_metadata(
                "requests",
                "99.99.99",
                client=client,
            )

    with pytest.raises(ReleaseNotFoundError):
        asyncio.run(run_test())


def test_invalid_package_name():
    with pytest.raises(ValueError):
        asyncio.run(
            fetch_package_release_metadata("", "2.31.0")
        )


def test_invalid_version():
    with pytest.raises(ValueError):
        asyncio.run(
            fetch_package_release_metadata("requests", "")
        )



def test_extract_available_versions():
    metadata = {
        "releases": {
            "2.9.0": [{"yanked": False}],
            "2.10.0": [{"yanked": False}],
            "2.11.0": [{"yanked": False}],
        }
    }

    result = extract_available_versions(metadata)

    assert result == ["2.9.0", "2.10.0", "2.11.0"]


def test_extract_available_versions_sorts_correctly():
    metadata = {
        "releases": {
            "2.10.0": [{"yanked": False}],
            "2.9.0": [{"yanked": False}],
            "2.8.0": [{"yanked": False}],
        }
    }

    result = extract_available_versions(metadata)

    assert result == ["2.8.0", "2.9.0", "2.10.0"]


def test_excludes_prereleases_by_default():
    metadata = {
        "releases": {
            "2.30.0": [{"yanked": False}],
            "2.31.0rc1": [{"yanked": False}],
            "2.32.0.dev1": [{"yanked": False}],
        }
    }

    result = extract_available_versions(metadata)

    assert result == ["2.30.0"]


def test_can_include_prereleases():
    metadata = {
        "releases": {
            "2.30.0": [{"yanked": False}],
            "2.31.0rc1": [{"yanked": False}],
        }
    }

    result = extract_available_versions(
        metadata,
        include_prereleases=True,
    )

    assert result == ["2.30.0", "2.31.0rc1"]


def test_excludes_yanked_releases_by_default():
    metadata = {
        "releases": {
            "2.30.0": [{"yanked": False}],
            "2.31.0": [{"yanked": True}],
        }
    }

    result = extract_available_versions(metadata)

    assert result == ["2.30.0"]


def test_can_include_yanked_releases():
    metadata = {
        "releases": {
            "2.30.0": [{"yanked": False}],
            "2.31.0": [{"yanked": True}],
        }
    }

    result = extract_available_versions(
        metadata,
        include_yanked=True,
    )

    assert result == ["2.30.0", "2.31.0"]


def test_skips_empty_and_invalid_releases():
    metadata = {
        "releases": {
            "2.30.0": [{"yanked": False}],
            "2.31.0": [],
            "not-a-version": [{"yanked": False}],
        }
    }

    result = extract_available_versions(metadata)

    assert result == ["2.30.0"]


def test_invalid_metadata_raises_error():
    with pytest.raises(ValueError):
        extract_available_versions([])


def test_missing_releases_raises_error():
    with pytest.raises(ValueError):
        extract_available_versions({"info": {"name": "requests"}})




def test_extract_requires_python():
    metadata = {
        "info": {
            "name": "requests",
            "requires_python": ">=3.8",
        }
    }

    result = extract_requires_python(metadata)

    assert result == ">=3.8"


def test_extract_requires_python_when_missing():
    metadata = {
        "info": {
            "name": "requests",
            "requires_python": None,
        }
    }

    result = extract_requires_python(metadata)

    assert result is None


def test_python_version_is_compatible():
    assert is_python_version_compatible(">=3.8", "3.9") is True


def test_python_version_is_incompatible():
    assert is_python_version_compatible(">=3.10", "3.9") is False


def test_python_version_with_range():
    assert is_python_version_compatible(">=3.8,<4.0", "3.11") is True
    assert is_python_version_compatible(">=3.8,<4.0", "4.0") is False


def test_missing_python_requirement_is_compatible():
    assert is_python_version_compatible(None, "3.9") is True


def test_invalid_python_version():
    with pytest.raises(ValueError):
        is_python_version_compatible(">=3.8", "invalid-version")


def test_invalid_python_requirement():
    with pytest.raises(ValueError):
        is_python_version_compatible("invalid-specifier", "3.9")


def test_filter_versions_by_python():
    release_metadata = {
        "2.0.0": {
            "info": {"requires_python": ">=3.8"}
        },
        "2.1.0": {
            "info": {"requires_python": ">=3.10"}
        },
        "2.2.0": {
            "info": {"requires_python": ">=3.9,<4.0"}
        },
    }

    result = filter_versions_by_python(
        release_metadata,
        "3.9",
    )

    assert result == ["2.0.0", "2.2.0"]


def test_filter_versions_sorts_correctly():
    release_metadata = {
        "2.10.0": {
            "info": {"requires_python": ">=3.8"}
        },
        "2.9.0": {
            "info": {"requires_python": ">=3.8"}
        },
    }

    result = filter_versions_by_python(
        release_metadata,
        "3.9",
    )

    assert result == ["2.9.0", "2.10.0"]


def test_filter_versions_skips_invalid_release_versions():
    release_metadata = {
        "2.0.0": {
            "info": {"requires_python": ">=3.8"}
        },
        "invalid-version": {
            "info": {"requires_python": ">=3.8"}
        },
    }

    result = filter_versions_by_python(
        release_metadata,
        "3.9",
    )

    assert result == ["2.0.0"]



def test_fetch_metadata_for_multiple_versions():
    requested_paths = []

    def handler(request):
        requested_paths.append(request.url.path)

        version = request.url.path.split("/")[-2]

        return httpx.Response(
            200,
            json={
                "info": {
                    "name": "requests",
                    "version": version,
                    "requires_python": ">=3.8",
                }
            },
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(transport=transport) as client:
            return await fetch_release_metadata_for_versions(
                "requests",
                ["2.30.0", "2.31.0", "2.32.0"],
                client=client,
            )

    result = asyncio.run(run_test())

    assert len(result) == 3
    assert result["2.30.0"]["info"]["version"] == "2.30.0"
    assert result["2.31.0"]["info"]["version"] == "2.31.0"
    assert result["2.32.0"]["info"]["version"] == "2.32.0"
    assert len(requested_paths) == 3


def test_fetch_metadata_for_empty_version_list():
    async def run_test():
        transport = httpx.MockTransport(
            lambda request: httpx.Response(500)
        )

        async with httpx.AsyncClient(transport=transport) as client:
            return await fetch_release_metadata_for_versions(
                "requests",
                [],
                client=client,
            )

    result = asyncio.run(run_test())

    assert result == {}


def test_fetch_metadata_rejects_invalid_versions():
    async def run_test():
        await fetch_release_metadata_for_versions(
            "requests",
            ["2.30.0", ""],
        )

    with pytest.raises(ValueError):
        asyncio.run(run_test())


def test_fetch_metadata_rejects_duplicate_versions():
    async def run_test():
        await fetch_release_metadata_for_versions(
            "requests",
            ["2.30.0", "2.30.0"],
        )

    with pytest.raises(ValueError):
        asyncio.run(run_test())


def test_fetch_metadata_rejects_invalid_concurrency():
    async def run_test():
        await fetch_release_metadata_for_versions(
            "requests",
            ["2.30.0"],
            max_concurrency=0,
        )

    with pytest.raises(ValueError):
        asyncio.run(run_test())






def test_discover_compatible_releases():
    def handler(request):
        path = request.url.path

        if path == "/pypi/requests/json":
            return httpx.Response(
                200,
                json={
                    "info": {
                        "name": "requests",
                        "version": "2.32.0",
                    },
                    "releases": {
                        "2.30.0": [{"yanked": False}],
                        "2.31.0": [{"yanked": False}],
                        "2.32.0": [{"yanked": False}],
                    },
                },
            )

        version = path.split("/")[-2]

        python_requirement = (
            ">=3.10" if version == "2.32.0" else ">=3.8"
        )

        return httpx.Response(
            200,
            json={
                "info": {
                    "name": "requests",
                    "version": version,
                    "requires_python": python_requirement,
                }
            },
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(transport=transport) as client:
            return await discover_compatible_releases(
                "requests",
                "3.9",
                client=client,
            )

    result = asyncio.run(run_test())

    assert result["package"] == "requests"
    assert result["latest_version"] == "2.32.0"
    assert result["python_version"] == "3.9"

    assert result["checked_versions"] == [
        "2.30.0",
        "2.31.0",
        "2.32.0",
    ]

    assert result["compatible_versions"] == [
        "2.30.0",
        "2.31.0",
    ]


def test_discover_compatible_releases_respects_max_versions():
    requested_release_versions = []

    def handler(request):
        path = request.url.path

        if path == "/pypi/example/json":
            return httpx.Response(
                200,
                json={
                    "info": {
                        "name": "example",
                        "version": "1.0.0",
                    },
                    "releases": {
                        f"1.0.{i}": [{"yanked": False}]
                        for i in range(1, 6)
                    },
                },
            )

        version = path.split("/")[-2]
        requested_release_versions.append(version)

        return httpx.Response(
            200,
            json={
                "info": {
                    "name": "example",
                    "version": version,
                    "requires_python": ">=3.8",
                }
            },
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(transport=transport) as client:
            return await discover_compatible_releases(
                "example",
                "3.9",
                client=client,
                max_versions=2,
            )

    result = asyncio.run(run_test())

    assert result["checked_versions"] == ["1.0.4", "1.0.5"]
    assert len(requested_release_versions) == 2
    assert result["compatible_versions"] == ["1.0.4", "1.0.5"]


def test_discover_compatible_releases_with_no_releases():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "info": {
                    "name": "example",
                    "version": "1.0.0",
                },
                "releases": {},
            },
        )

    async def run_test():
        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(transport=transport) as client:
            return await discover_compatible_releases(
                "example",
                "3.9",
                client=client,
            )

    result = asyncio.run(run_test())

    assert result["available_versions"] == []
    assert result["checked_versions"] == []
    assert result["compatible_versions"] == []


def test_discover_rejects_invalid_max_versions():
    async def run_test():
        await discover_compatible_releases(
            "requests",
            "3.9",
            max_versions=0,
        )

    with pytest.raises(ValueError):
        asyncio.run(run_test())
