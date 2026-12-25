
import asyncio

import pytest
from app.services.dependency_discovery import resolve_dependency_selections

from unittest.mock import AsyncMock, patch
from app.services.dependency_discovery import (
    collect_dependency_constraints,
)

from app.services.dependency_discovery import (
    extract_release_dependencies,
    discover_dependency_tree,
    select_compatible_version,
)


def test_extract_release_dependencies():
    metadata = {
        "info": {
            "name": "fastapi",
            "version": "0.115.0",
            "requires_dist": [
                "starlette>=0.37.2,<0.39.0",
                "pydantic>=1.7.4",
                "typing-extensions>=4.8.0",
            ],
        }
    }

    result = extract_release_dependencies(metadata)

    assert result["package"] == "fastapi"
    assert result["version"] == "0.115.0"
    assert len(result["dependencies"]) == 3

    dependency_names = [
        dependency["normalized_name"]
        for dependency in result["dependencies"]
    ]

    assert dependency_names == [
        "starlette",
        "pydantic",
        "typing-extensions",
    ]


def test_extract_release_dependencies_without_dependencies():
    metadata = {
        "info": {
            "name": "example",
            "version": "1.0.0",
            "requires_dist": None,
        }
    }

    result = extract_release_dependencies(metadata)

    assert result["package"] == "example"
    assert result["version"] == "1.0.0"
    assert result["dependencies"] == []


def test_extract_release_dependencies_with_missing_requires_dist():
    metadata = {
        "info": {
            "name": "example",
            "version": "1.0.0",
        }
    }

    result = extract_release_dependencies(metadata)

    assert result["dependencies"] == []


def test_invalid_metadata_type():
    with pytest.raises(ValueError):
        extract_release_dependencies([])


def test_missing_package_name():
    metadata = {
        "info": {
            "version": "1.0.0",
            "requires_dist": [],
        }
    }

    with pytest.raises(ValueError):
        extract_release_dependencies(metadata)


def test_missing_package_version():
    metadata = {
        "info": {
            "name": "example",
            "requires_dist": [],
        }
    }

    with pytest.raises(ValueError):
        extract_release_dependencies(metadata)


def test_invalid_requires_dist_type():
    metadata = {
        "info": {
            "name": "example",
            "version": "1.0.0",
            "requires_dist": "requests>=2.0",
        }
    }

    with pytest.raises(ValueError):
        extract_release_dependencies(metadata)


def test_discover_dependency_tree():
    root_metadata = {
        "info": {
            "name": "package-a",
            "version": "1.0.0",
            "requires_dist": ["package-b>=1.0"],
        }
    }

    child_metadata = {
        "info": {
            "name": "package-b",
            "version": "1.5.0",
            "requires_dist": ["package-c>=2.0"],
        }
    }

    grandchild_metadata = {
        "info": {
            "name": "package-c",
            "version": "2.5.0",
            "requires_dist": [],
        }
    }

    async def run_test():
        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(
                    side_effect=[
                        root_metadata,
                        child_metadata,
                        grandchild_metadata,
                    ]
                ),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(
                    side_effect=[
                        {"compatible_versions": ["1.0.0", "1.5.0"]},
                        {"compatible_versions": ["2.0.0", "2.5.0"]},
                    ]
                ),
            ),
        ):
            return await discover_dependency_tree(
                "package-a",
                "1.0.0",
                "3.9",
            )

    result = asyncio.run(run_test())

    assert len(result["nodes"]) == 3
    assert len(result["edges"]) == 2
    assert result["nodes"]["package-b"]["version"] == "1.5.0"
    assert result["nodes"]["package-c"]["version"] == "2.5.0"
    assert result["status"] == "completed"


def test_discover_dependency_tree_handles_cycles():
    root_metadata = {
        "info": {
            "name": "package-a",
            "version": "1.0.0",
            "requires_dist": ["package-b>=1.0"],
        }
    }

    child_metadata = {
        "info": {
            "name": "package-b",
            "version": "1.0.0",
            "requires_dist": ["package-a>=1.0"],
        }
    }

    async def run_test():
        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(
                    side_effect=[root_metadata, child_metadata]
                ),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(
                    return_value={
                        "compatible_versions": ["1.0.0"]
                    }
                ),
            ),
        ):
            return await discover_dependency_tree(
                "package-a",
                "1.0.0",
                "3.9",
            )

    result = asyncio.run(run_test())

    assert len(result["nodes"]) == 2
    assert len(result["visited"]) == 2
    assert result["status"] == "completed"


def test_discover_dependency_tree_detects_constraint_conflict():
    root_metadata = {
        "info": {
            "name": "package-a",
            "version": "1.0.0",
            "requires_dist": ["package-b>=1.0"],
        }
    }

    child_metadata = {
        "info": {
            "name": "package-b",
            "version": "1.5.0",
            "requires_dist": ["package-a<1.0"],
        }
    }

    async def run_test():
        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(
                    side_effect=[root_metadata, child_metadata]
                ),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(
                    return_value={
                        "compatible_versions": ["1.5.0"]
                    }
                ),
            ),
        ):
            return await discover_dependency_tree(
                "package-a",
                "1.0.0",
                "3.9",
            )

    result = asyncio.run(run_test())

    assert len(result["conflicts"]) == 1
    assert result["conflicts"][0]["package"] == "package-a"
    assert result["status"] == "completed_with_issues"


def test_discover_dependency_tree_respects_package_limit():
    root_metadata = {
        "info": {
            "name": "package-a",
            "version": "1.0.0",
            "requires_dist": ["package-b>=1.0"],
        }
    }

    async def run_test():
        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(return_value=root_metadata),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(
                    return_value={
                        "compatible_versions": ["1.0.0"]
                    }
                ),
            ),
        ):
            return await discover_dependency_tree(
                "package-a",
                "1.0.0",
                "3.9",
                max_packages=1,
            )

    result = asyncio.run(run_test())

    assert result["status"] == "limit_reached"


def test_select_compatible_version_with_multiple_constraints():
    candidates = [
        "2.25.0",
        "2.28.0",
        "2.29.0",
        "2.30.0",
        "2.31.0",
    ]

    constraints = [
        ">=2.20,<3.0",
        ">=2.28,<2.32",
        "<2.31",
    ]

    result = select_compatible_version(candidates, constraints)

    assert result == "2.30.0"


def test_select_compatible_version_returns_none_for_conflict():
    candidates = ["2.20.0", "2.25.0", "2.30.0"]

    constraints = [
        ">=2.28",
        "<2.20",
    ]

    result = select_compatible_version(candidates, constraints)

    assert result is None


def test_select_compatible_version_with_one_constraint():
    candidates = ["1.0.0", "1.5.0", "2.0.0"]

    result = select_compatible_version(
        candidates,
        [">=1.2,<2.0"],
    )

    assert result == "1.5.0"


def test_select_compatible_version_without_constraints():
    candidates = ["1.0.0", "2.0.0", "3.0.0"]

    result = select_compatible_version(candidates, [])

    assert result == "3.0.0"


def test_select_compatible_version_with_empty_candidates():
    result = select_compatible_version([], [">=1.0"])

    assert result is None


def test_select_compatible_version_invalid_constraint():
    with pytest.raises(ValueError):
        select_compatible_version(
            ["1.0.0"],
            [">>2.0"],
        )


def test_select_compatible_version_invalid_candidate():
    with pytest.raises(ValueError):
        select_compatible_version(
            ["invalid-version"],
            [">=1.0"],
        )



def test_collect_dependency_constraints_from_multiple_packages():
    edges = [
        {
            "source": "package-b",
            "target": "package-d",
            "specifier": ">=2.0",
        },
        {
            "source": "package-c",
            "target": "package-d",
            "specifier": "<3.0",
        },
    ]

    result = collect_dependency_constraints(edges)

    assert result["package-d"]["constraints"] == [
        ">=2.0",
        "<3.0",
    ]

    assert result["package-d"]["sources"] == [
        "package-b",
        "package-c",
    ]


def test_collect_dependency_constraints_avoids_duplicates():
    edges = [
        {
            "source": "package-b",
            "target": "package-d",
            "specifier": ">=2.0",
        },
        {
            "source": "package-b",
            "target": "package-d",
            "specifier": ">=2.0",
        },
    ]

    result = collect_dependency_constraints(edges)

    assert result["package-d"]["constraints"] == [">=2.0"]
    assert result["package-d"]["sources"] == ["package-b"]


def test_collect_dependency_constraints_with_empty_edges():
    result = collect_dependency_constraints([])

    assert result == {}


def test_collect_dependency_constraints_invalid_input():
    with pytest.raises(ValueError):
        collect_dependency_constraints("invalid")



def test_resolve_dependency_selections_with_multiple_constraints():
    edges = [
        {
            "source": "package-b",
            "target": "package-d",
            "specifier": ">=2.0",
        },
        {
            "source": "package-c",
            "target": "package-d",
            "specifier": "<3.0",
        },
    ]

    available_versions = {
        "package-d": ["1.0.0", "2.0.0", "2.5.0", "3.0.0"],
    }

    result = resolve_dependency_selections(
        edges,
        available_versions,
    )

    assert result["selected"]["package-d"] == "2.5.0"
    assert result["conflicts"] == []
    assert result["unresolved"] == []
    assert result["status"] == "completed"


def test_resolve_dependency_selections_detects_conflict():
    edges = [
        {
            "source": "package-b",
            "target": "package-d",
            "specifier": ">=3.0",
        },
        {
            "source": "package-c",
            "target": "package-d",
            "specifier": "<2.0",
        },
    ]

    available_versions = {
        "package-d": ["1.0.0", "2.0.0", "3.0.0"],
    }

    result = resolve_dependency_selections(
        edges,
        available_versions,
    )

    assert result["selected"] == {}
    assert len(result["conflicts"]) == 1
    assert result["conflicts"][0]["package"] == "package-d"
    assert result["status"] == "completed_with_issues"


def test_resolve_dependency_selections_missing_metadata():
    edges = [
        {
            "source": "package-b",
            "target": "package-d",
            "specifier": ">=2.0",
        },
    ]

    result = resolve_dependency_selections(edges, {})

    assert result["selected"] == {}
    assert len(result["unresolved"]) == 1
    assert result["status"] == "completed_with_issues"


def test_resolve_dependency_selections_empty_graph():
    result = resolve_dependency_selections([], {})

    assert result["selected"] == {}
    assert result["conflicts"] == []
    assert result["unresolved"] == []
    assert result["status"] == "completed"



import asyncio
from unittest.mock import AsyncMock, patch

from app.services.dependency_discovery import discover_dependency_tree


def test_dependency_with_matching_marker_is_discovered():
    async def run_test():
        root_metadata = {
            "info": {
                "name": "root",
                "version": "1.0",
                "requires_dist": [
                    'requests>=2.0; python_version >= "3.10"'
                ],
            }
        }

        requests_metadata = {
            "info": {
                "name": "requests",
                "version": "2.31.0",
                "requires_dist": [],
            }
        }

        async def mock_fetch(package_name, version, client=None):
            if package_name == "root":
                return root_metadata

            if package_name == "requests":
                return requests_metadata

            raise ValueError(f"Unexpected package: {package_name}")

        candidates = {
            "compatible_versions": ["2.31.0"]
        }

        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(side_effect=mock_fetch),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(return_value=candidates),
            ),
        ):
            result = await discover_dependency_tree(
                "root",
                "1.0",
                "3.11",
            )

        assert "requests" in result["nodes"]
        assert len(result["edges"]) == 1
        assert result["skipped_dependencies"] == []
        assert result["status"] == "completed"

    asyncio.run(run_test())


def test_dependency_with_non_matching_marker_is_skipped():
    async def run_test():
        metadata = {
            "info": {
                "name": "root",
                "version": "1.0",
                "requires_dist": [
                    'pywin32; sys_platform == "win32"'
                ],
            }
        }

        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(return_value=metadata),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(),
            ) as mock_discover,
        ):
            result = await discover_dependency_tree(
                "root",
                "1.0",
                "3.11",
                environment={"sys_platform": "linux"},
            )

        assert "pywin32" not in result["nodes"]
        assert result["edges"] == []
        assert len(result["skipped_dependencies"]) == 1
        mock_discover.assert_not_called()

    asyncio.run(run_test())


def test_dependency_without_marker_is_discovered():
    async def run_test():
        metadata = {
            "info": {
                "name": "root",
                "version": "1.0",
                "requires_dist": ["requests>=2.0"],
            }
        }

        candidates = {
            "compatible_versions": ["2.31.0"]
        }

        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(return_value=metadata),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(return_value=candidates),
            ),
        ):
            result = await discover_dependency_tree(
                "root",
                "1.0",
                "3.11",
            )

        assert "requests" in result["nodes"]
        assert result["skipped_dependencies"] == []

    asyncio.run(run_test())




def test_package_is_reprocessed_when_selected_version_changes():
    async def run_test():
        root_metadata = {
            "info": {
                "name": "root",
                "version": "1.0",
                "requires_dist": [
                    "package-b",
                    "package-c",
                ],
            }
        }

        package_b_metadata = {
            "info": {
                "name": "package-b",
                "version": "1.0",
                "requires_dist": [
                    "package-d>=2.0",
                ],
            }
        }

        package_c_metadata = {
            "info": {
                "name": "package-c",
                "version": "1.0",
                "requires_dist": [
                    "package-d<3.0",
                ],
            }
        }

        package_d_v3_metadata = {
            "info": {
                "name": "package-d",
                "version": "3.0",
                "requires_dist": [
                    "old-child>=1.0",
                ],
            }
        }

        package_d_v2_metadata = {
            "info": {
                "name": "package-d",
                "version": "2.9",
                "requires_dist": [
                    "new-child>=1.0",
                ],
            }
        }

        empty_metadata = lambda name, version: {
            "info": {
                "name": name,
                "version": version,
                "requires_dist": [],
            }
        }

        release_metadata = {
            ("root", "1.0"): root_metadata,
            ("package-b", "1.0"): package_b_metadata,
            ("package-c", "1.0"): package_c_metadata,
            ("package-d", "3.0"): package_d_v3_metadata,
            ("package-d", "2.9"): package_d_v2_metadata,
            ("old-child", "1.0"): empty_metadata("old-child", "1.0"),
            ("new-child", "1.0"): empty_metadata("new-child", "1.0"),
        }

        async def mock_fetch(package_name, version, client=None):
            return release_metadata[(package_name, version)]

        versions = {
            "package-b": ["1.0"],
            "package-c": ["1.0"],
            "package-d": ["3.0", "2.9"],
            "old-child": ["1.0"],
            "new-child": ["1.0"],
        }

        async def mock_discover(package_name, python_version,
                                client=None, max_versions=20):
            return {
                "compatible_versions": versions[package_name]
            }

        with (
            patch(
                "app.services.dependency_discovery.fetch_package_release_metadata",
                new=AsyncMock(side_effect=mock_fetch),
            ),
            patch(
                "app.services.dependency_discovery.discover_compatible_releases",
                new=AsyncMock(side_effect=mock_discover),
            ),
        ):
            result = await discover_dependency_tree(
                "root",
                "1.0",
                "3.11",
            )

        assert result["nodes"]["package-d"]["version"] == "2.9"

        assert "new-child" in result["nodes"]
        assert "old-child" not in result["nodes"]

        assert result["processed_versions"]["package-d"] == "2.9"

    asyncio.run(run_test())
