
import asyncio
from unittest.mock import AsyncMock, patch

from app.services.resolution_service import resolve_package_dependencies


def test_resolution_service_collects_metadata_and_calls_resolver():
    root_metadata = {
        "info": {
            "name": "root-package",
            "version": "1.0.0",
            "requires_dist": ["child-package>=1.0"],
        }
    }

    child_metadata_v2 = {
        "info": {
            "name": "child-package",
            "version": "2.0.0",
            "requires_dist": [],
        }
    }

    child_metadata_v1 = {
        "info": {
            "name": "child-package",
            "version": "1.0.0",
            "requires_dist": [],
        }
    }

    async def run_test():
        with (
            patch(
                "app.services.resolution_service.fetch_package_release_metadata",
                new=AsyncMock(side_effect=[
                    root_metadata,
                    child_metadata_v2,
                    child_metadata_v1,
                ]),
            ) as mock_fetch,
            patch(
                "app.services.resolution_service.discover_compatible_releases",
                new=AsyncMock(return_value={
                    "compatible_versions": ["2.0.0", "1.0.0"]
                }),
            ),
            patch(
                "app.services.resolution_service.resolve_with_backtracking",
                return_value={"status": "resolved", "assignments": {
                    "root-package": "1.0.0",
                    "child-package": "2.0.0",
                }},
            ) as mock_resolver,
        ):
            result = await resolve_package_dependencies(
                "root-package",
                "1.0.0",
                "3.12",
            )

            assert result["resolution"]["status"] == "resolved"

            resolver_kwargs = mock_resolver.call_args.kwargs

            assert resolver_kwargs["root_package"] == "root-package"
            assert resolver_kwargs["root_version"] == "1.0.0"

            assert resolver_kwargs["available_versions"] == {
                "root-package": ["1.0.0"],
                "child-package": ["2.0.0", "1.0.0"],
            }

            assert "2.0.0" in (
                resolver_kwargs["dependencies_by_version"]["child-package"]
            )

            assert mock_fetch.await_count == 3

    asyncio.run(run_test())
