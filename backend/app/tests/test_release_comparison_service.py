
import pytest

from unittest.mock import AsyncMock, patch

from app.services.release_comparison_service import (
    compare_package_releases,
    ReleaseComparisonError,
)


def make_metadata(name, version, dependencies):
    return {
        "info": {
            "name": name,
            "version": version,
            "requires_python": ">=3.9",
            "requires_dist": dependencies,
        }
    }


@pytest.mark.anyio
async def test_compare_package_releases_success():
    current_metadata = make_metadata(
        "demo-package",
        "1.0.0",
        ["requests>=2.20"],
    )

    target_metadata = make_metadata(
        "demo-package",
        "2.0.0",
        ["requests>=2.25", "urllib3<3"],
    )

    with patch(
        "app.services.release_comparison_service.fetch_package_release_metadata",
        new=AsyncMock(side_effect=[
            current_metadata,
            target_metadata,
        ]),
    ) as mock_fetch:

        result = await compare_package_releases(
            "demo-package",
            "1.0.0",
            "2.0.0",
        )

    assert result["package"] == "demo-package"
    assert result["current_version"] == "1.0.0"
    assert result["target_version"] == "2.0.0"

    comparison = result["comparison"]

    assert len(comparison["added"]) == 1
    assert len(comparison["changed"]) == 1
    assert comparison["summary"]["added_count"] == 1
    assert comparison["summary"]["changed_count"] == 1

    assert mock_fetch.await_count == 2


@pytest.mark.anyio
async def test_compare_package_releases_same_version_rejected():
    with pytest.raises(ValueError):
        await compare_package_releases(
            "demo-package",
            "1.0.0",
            "1.0.0",
        )


@pytest.mark.anyio
async def test_compare_package_releases_invalid_package_name():
    with pytest.raises(ValueError):
        await compare_package_releases(
            "",
            "1.0.0",
            "2.0.0",
        )




from app.services.package_metadata import (
    MetadataFetchError,
    ReleaseNotFoundError,
)


@pytest.mark.anyio
async def test_release_not_found_error():
    with patch(
        "app.services.release_comparison_service.fetch_package_release_metadata",
        new=AsyncMock(
            side_effect=ReleaseNotFoundError(
                "Release demo-package==9.9.9 was not found"
            )
        ),
    ):
        with pytest.raises(
            ReleaseComparisonError,
            match="was not found",
        ):
            await compare_package_releases(
                "demo-package",
                "9.9.9",
                "2.0.0",
            )


@pytest.mark.anyio
async def test_pypi_connection_error():
    with patch(
        "app.services.release_comparison_service.fetch_package_release_metadata",
        new=AsyncMock(
            side_effect=MetadataFetchError(
                "Could not connect to PyPI"
            )
        ),
    ):
        with pytest.raises(
            ReleaseComparisonError,
            match="Could not connect to PyPI",
        ):
            await compare_package_releases(
                "demo-package",
                "1.0.0",
                "2.0.0",
            )
