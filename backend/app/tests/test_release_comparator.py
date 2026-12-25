
import pytest

from app.services.release_comparator import (
    compare_release_dependencies,
)


def make_dependency(name, specifier):
    return {
        "name": name,
        "normalized_name": name,
        "specifier": specifier,
        "marker": None,
        "raw_requirement": name + specifier,
    }

def dependency(name, specifier=""):
    return {
        "name": name,
        "normalized_name": name,
        "specifier": specifier,
        "marker": None,
        "raw_requirement": name + specifier,
    }


def test_detects_added_removed_changed_and_unchanged():
    current = [
        dependency("requests", ">=2.20"),
        dependency("numpy", ">=1.24"),
        dependency("urllib3", ">=1.26"),
    ]

    target = [
        dependency("requests", ">=2.25"),
        dependency("pandas", ">=2.0"),
        dependency("urllib3", ">=1.26"),
    ]

    result = compare_release_dependencies(current, target)

    assert len(result["added"]) == 1
    assert result["added"][0]["normalized_name"] == "pandas"

    assert len(result["removed"]) == 1
    assert result["removed"][0]["normalized_name"] == "numpy"

    assert len(result["changed"]) == 1
    assert result["changed"][0]["name"] == "requests"

    assert len(result["unchanged"]) == 1
    assert result["unchanged"][0]["normalized_name"] == "urllib3"


def test_handles_empty_dependencies():
    result = compare_release_dependencies([], [])

    assert result["added"] == []
    assert result["removed"] == []
    assert result["changed"] == []
    assert result["unchanged"] == []


def test_detects_all_dependencies_as_added():
    target = [dependency("requests", ">=2.0")]

    result = compare_release_dependencies([], target)

    assert len(result["added"]) == 1
    assert result["removed"] == []


def test_detects_all_dependencies_as_removed():
    current = [dependency("requests", ">=2.0")]

    result = compare_release_dependencies(current, [])

    assert len(result["removed"]) == 1
    assert result["added"] == []


def test_rejects_invalid_input():
    with pytest.raises(ValueError):
        compare_release_dependencies("invalid", [])


def test_supports_same_package_with_different_specifiers():
    current = [
        dependency("requests", ">=2.0"),
        dependency("requests", ">=2.5"),
    ]

    result = compare_release_dependencies(current, [])

    assert result["summary"]["removed_count"] == 2
    assert result["summary"]["added_count"] == 0


def test_changed_dependency_includes_constraint_impact():
    current = [
        make_dependency("requests", ">=2.20")
    ]

    target = [
        make_dependency("requests", ">=2.25")
    ]

    result = compare_release_dependencies(
        current,
        target,
        candidate_versions={
            "requests": ["2.20", "2.22", "2.25", "2.28"]
        },
    )

    change = result["changed"][0]

    assert change["constraint_impact"]["impact"] == "more_restrictive"
    assert change["constraint_impact"]["removed_candidates"] == [
        "2.20",
        "2.22",
    ]


def test_changed_dependency_without_candidates():
    current = [
        make_dependency("requests", ">=2.20")
    ]

    target = [
        make_dependency("requests", ">=2.25")
    ]

    result = compare_release_dependencies(current, target)

    assert len(result["changed"]) == 1
    assert result["changed"][0]["constraint_impact"] is None



def test_supports_same_package_with_different_markers():
    current = [
        {
            **dependency("brotli", ">=1.0"),
            "marker": 'python_version < "3.11"',
        },
        {
            **dependency("brotli", ">=1.1"),
            "marker": 'python_version >= "3.11"',
        },
    ]

    result = compare_release_dependencies(current, current.copy())

    assert result["summary"]["unchanged_count"] == 2
    assert result["summary"]["changed_count"] == 0


def test_detects_change_in_one_conditional_declaration():
    current = [
        {
            **dependency("brotli", ">=1.0"),
            "marker": 'python_version < "3.11"',
        },
        {
            **dependency("brotli", ">=1.1"),
            "marker": 'python_version >= "3.11"',
        },
    ]

    target = [
        {
            **dependency("brotli", ">=1.0"),
            "marker": 'python_version < "3.11"',
        },
        {
            **dependency("brotli", ">=2.0"),
            "marker": 'python_version >= "3.11"',
        },
    ]

    result = compare_release_dependencies(current, target)

    assert result["summary"]["unchanged_count"] == 1
    assert result["summary"]["changed_count"] == 1
    assert result["summary"]["added_count"] == 0
    assert result["summary"]["removed_count"] == 0


def test_detects_removed_conditional_declaration():
    current = [
        {
            **dependency("brotli", ">=1.0"),
            "marker": 'python_version < "3.11"',
        },
        {
            **dependency("brotli", ">=1.1"),
            "marker": 'python_version >= "3.11"',
        },
    ]

    target = [
        {
            **dependency("brotli", ">=1.0"),
            "marker": 'python_version < "3.11"',
        },
    ]

    result = compare_release_dependencies(current, target)

    assert result["summary"]["unchanged_count"] == 1
    assert result["summary"]["removed_count"] == 1
