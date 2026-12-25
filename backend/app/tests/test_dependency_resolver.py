
from app.services.dependency_resolver import resolve_with_backtracking


def test_resolver_backtracks_to_find_valid_versions():

    available_versions = {
        "package-a": ["1.0.0"],
        "package-b": ["2.0.0", "1.5.0"],
        "package-c": ["1.0.0"],
        "package-d": ["3.0.0", "2.9.0"],
    }

    dependencies_by_version = {
        "package-a": {
            "1.0.0": [
                {"name": "package-b", "specifier": ">=1.0"},
                {"name": "package-c", "specifier": ">=1.0"},
            ]
        },
        "package-b": {
            "2.0.0": [
                {"name": "package-d", "specifier": ">=3.0"}
            ],
            "1.5.0": [
                {"name": "package-d", "specifier": ">=2.0"}
            ],
        },
        "package-c": {
            "1.0.0": [
                {"name": "package-d", "specifier": "<3.0"}
            ]
        },
        "package-d": {
            "3.0.0": [],
            "2.9.0": [],
        },
    }

    result = resolve_with_backtracking(
        "package-a",
        "1.0.0",
        available_versions,
        dependencies_by_version,
    )

    assert result["status"] == "resolved"
    assert result["selected"]["package-b"] == "1.5.0"
    assert result["selected"]["package-d"] == "2.9.0"


def test_resolver_reports_unresolvable_conflict():

    available_versions = {
        "package-a": ["1.0.0"],
        "package-b": ["1.0.0"],
    }

    dependencies_by_version = {
        "package-a": {
            "1.0.0": [
                {"name": "package-b", "specifier": ">=2.0"}
            ]
        },
        "package-b": {
            "1.0.0": [],
        },
    }

    result = resolve_with_backtracking(
        "package-a",
        "1.0.0",
        available_versions,
        dependencies_by_version,
    )

    assert result["status"] == "conflict"
    assert result["selected"] == {}


def test_resolver_handles_circular_dependencies():

    available_versions = {
        "package-a": ["1.0.0"],
        "package-b": ["1.0.0"],
    }

    dependencies_by_version = {
        "package-a": {
            "1.0.0": [
                {"name": "package-b", "specifier": ">=1.0"}
            ]
        },
        "package-b": {
            "1.0.0": [
                {"name": "package-a", "specifier": ">=1.0"}
            ]
        },
    }

    result = resolve_with_backtracking(
        "package-a",
        "1.0.0",
        available_versions,
        dependencies_by_version,
    )

    assert result["status"] == "resolved"
    assert result["selected"]["package-b"] == "1.0.0"


def test_resolver_respects_initial_constraints():

    available_versions = {
        "package-a": ["1.0.0"],
        "package-b": ["3.0.0", "2.0.0"],
    }

    dependencies_by_version = {
        "package-a": {
            "1.0.0": [],
        },
        "package-b": {
            "3.0.0": [],
            "2.0.0": [],
        },
    }

    result = resolve_with_backtracking(
        "package-a",
        "1.0.0",
        available_versions,
        dependencies_by_version,
        initial_constraints={
            "package-b": ["<3.0"],
        },
    )

    assert result["status"] == "resolved"
    assert result["selected"]["package-b"] == "2.0.0"
