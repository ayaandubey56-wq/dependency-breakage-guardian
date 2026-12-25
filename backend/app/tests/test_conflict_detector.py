
import pytest

from app.services.conflict_detector import check_constraints_against_candidates


def test_detects_conflict_when_no_version_satisfies_all_constraints():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">=2.20,<2.25",
        },
        {
            "source": "package-b",
            "target": "requests",
            "specifier": ">=2.28,<3.0",
        },
    ]

    available_versions = {
        "requests": ["2.20.0", "2.24.0", "2.28.0", "2.30.0"],
    }

    results = check_constraints_against_candidates(
        dependency_edges,
        available_versions,
    )

    assert len(results) == 1
    assert results[0]["package"] == "requests"
    assert results[0]["status"] == "conflict"
    assert results[0]["compatible_versions"] == []


def test_returns_compatible_when_a_version_satisfies_all_constraints():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">=2.20,<3.0",
        },
        {
            "source": "package-b",
            "target": "requests",
            "specifier": ">=2.28",
        },
    ]

    available_versions = {
        "requests": ["2.20.0", "2.28.0", "2.30.0"],
    }

    results = check_constraints_against_candidates(
        dependency_edges,
        available_versions,
    )

    assert len(results) == 1
    assert results[0]["package"] == "requests"
    assert results[0]["status"] == "compatible"
    assert results[0]["compatible_versions"] == ["2.28.0", "2.30.0"]


def test_returns_unresolved_when_candidate_metadata_is_missing():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">=2.20",
        },
    ]

    available_versions = {}

    results = check_constraints_against_candidates(
        dependency_edges,
        available_versions,
    )

    assert len(results) == 1
    assert results[0]["package"] == "requests"
    assert results[0]["status"] == "unresolved"
    assert results[0]["compatible_versions"] == []


def test_returns_unresolved_when_candidate_list_is_empty():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">=2.20",
        },
    ]

    available_versions = {
        "requests": [],
    }

    results = check_constraints_against_candidates(
        dependency_edges,
        available_versions,
    )

    assert len(results) == 1
    assert results[0]["package"] == "requests"
    assert results[0]["status"] == "unresolved"
    assert results[0]["compatible_versions"] == []


def test_checks_multiple_packages_independently():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">=2.20",
        },
        {
            "source": "package-b",
            "target": "urllib3",
            "specifier": ">=1.26,<3.0",
        },
    ]

    available_versions = {
        "requests": ["2.20.0", "2.30.0"],
        "urllib3": ["1.26.0", "2.0.0"],
    }

    results = check_constraints_against_candidates(
        dependency_edges,
        available_versions,
    )

    assert len(results) == 2

    statuses = {
        result["package"]: result["status"]
        for result in results
    }

    assert statuses == {
        "requests": "compatible",
        "urllib3": "compatible",
    }


def test_raises_error_for_invalid_constraint():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">>2.0",
        },
    ]

    available_versions = {
        "requests": ["2.30.0"],
    }

    with pytest.raises(ValueError):
        check_constraints_against_candidates(
            dependency_edges,
            available_versions,
        )


def test_raises_error_for_invalid_candidate_version():
    dependency_edges = [
        {
            "source": "package-a",
            "target": "requests",
            "specifier": ">=2.0",
        },
    ]

    available_versions = {
        "requests": ["not-a-valid-version"],
    }

    with pytest.raises(ValueError):
        check_constraints_against_candidates(
            dependency_edges,
            available_versions,
        )
