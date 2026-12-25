import pytest



from app.services.breakage_detector import (
    detect_major_version_change,
    detect_python_compatibility_change,
    BreakageDetectionError,
    analyze_release_breakage,
    compare_release_dependencies,
    filter_applicable_dependencies,
)

def test_major_version_change_detected():
    result = detect_major_version_change("1.5.0", "2.0.0")

    assert result["detected"] is True
    assert result["risk"] == "elevated"
    assert result["current_major"] == 1
    assert result["target_major"] == 2


def test_no_major_version_change():
    result = detect_major_version_change("1.2.0", "1.8.0")

    assert result["detected"] is False
    assert result["risk"] == "normal"


def test_invalid_current_version():
    with pytest.raises(BreakageDetectionError):
        detect_major_version_change("invalid", "2.0.0")


def test_invalid_target_version():
    with pytest.raises(BreakageDetectionError):
        detect_major_version_change("1.0.0", "invalid")


def test_target_version_must_be_newer():
    with pytest.raises(BreakageDetectionError):
        detect_major_version_change("2.0.0", "1.0.0")


def test_same_version_rejected():
    with pytest.raises(BreakageDetectionError):
        detect_major_version_change("1.0.0", "1.0.0")



def test_python_compatibility_dropped():
    result = detect_python_compatibility_change(
        ">=3.8",
        ">=3.10",
        "3.9",
    )

    assert result["detected"] is True
    assert result["current_compatible"] is True
    assert result["target_compatible"] is False
    assert result["risk"] == "high"


def test_python_compatibility_added():
    result = detect_python_compatibility_change(
        ">=3.10",
        ">=3.8",
        "3.9",
    )

    assert result["detected"] is True
    assert result["current_compatible"] is False
    assert result["target_compatible"] is True
    assert result["risk"] == "low"


def test_python_compatibility_unchanged():
    result = detect_python_compatibility_change(
        ">=3.8",
        ">=3.9",
        "3.11",
    )

    assert result["detected"] is False
    assert result["risk"] == "normal"


def test_invalid_python_requirement():
    with pytest.raises(BreakageDetectionError):
        detect_python_compatibility_change(
            ">=3.8",
            "invalid-requirement",
            "3.9",
        )


def test_python_version_without_requirement():
    result = detect_python_compatibility_change(
        None,
        ">=3.8",
        "3.11",
    )

    assert result["current_compatible"] is True
    assert result["target_compatible"] is True
    assert result["detected"] is False



def test_analyze_release_breakage():
    current_dependencies = [
        {
            "name": "requests",
            "normalized_name": "requests",
            "specifier": ">=2.20",
        },
        {
            "name": "urllib3",
            "normalized_name": "urllib3",
            "specifier": "<3",
        },
    ]

    target_dependencies = [
        {
            "name": "requests",
            "normalized_name": "requests",
            "specifier": ">=2.25",
        },
    ]

    result = analyze_release_breakage(
        package_name="demo-package",
        current_version="1.5.0",
        target_version="2.0.0",
        current_requires_python=">=3.8",
        target_requires_python=">=3.10",
        python_version="3.9",
        current_dependencies=current_dependencies,
        target_dependencies=target_dependencies,
    )

    assert result["overall_risk"] == "high"
    assert result["finding_count"] == 4

    finding_types = [
        finding["finding_type"]
        for finding in result["findings"]
    ]

    assert "major_version_change" in finding_types
    assert "python_compatibility_change" in finding_types
    assert "dependency_removed" in finding_types
    assert "dependency_constraint_changed" in finding_types




def test_analyze_release_breakage_with_candidate_versions():

    current_dependencies = [
        {
            "name": "urllib3",
            "normalized_name": "urllib3",
            "specifier": "<3",
        }
    ]

    target_dependencies = [
        {
            "name": "urllib3",
            "normalized_name": "urllib3",
            "specifier": "<2",
        }
    ]

    result = analyze_release_breakage(
        package_name="demo-package",
        current_version="1.0.0",
        target_version="2.0.0",
        current_requires_python=">=3.8",
        target_requires_python=">=3.8",
        python_version="3.11",
        current_dependencies=current_dependencies,
        target_dependencies=target_dependencies,
        candidate_versions={
            "urllib3": [
                "1.26.18",
                "2.0.0",
                "2.1.0",
                "2.2.0",
            ]
        },
    )

    assert result["finding_count"] == 2

    constraint_finding = next(
        finding
        for finding in result["findings"]
        if finding["finding_type"] == "dependency_constraint_changed"
    )

    impact = constraint_finding["constraint_impact"]
    print("\nCONSTRAINT IMPACT:", impact)

    assert impact is not None
    assert impact["impact"] == "more_restrictive"
    assert "2.0.0" in impact["removed_candidates"]
    assert "2.1.0" in impact["removed_candidates"]
    assert "2.2.0" in impact["removed_candidates"]




def test_windows_dependency_included_on_windows():
    dependencies = [
        {
            "name": "colorama",
            "normalized_name": "colorama",
            "specifier": ">=0.4",
            "marker": 'sys_platform == "win32"',
        }
    ]

    result = filter_applicable_dependencies(
        dependencies,
        {"sys_platform": "win32"},
        [],
    )

    assert len(result) == 1
    assert result[0]["name"] == "colorama"


def test_windows_dependency_excluded_on_linux():
    dependencies = [
        {
            "name": "colorama",
            "normalized_name": "colorama",
            "specifier": ">=0.4",
            "marker": 'sys_platform == "win32"',
        }
    ]

    result = filter_applicable_dependencies(
        dependencies,
        {"sys_platform": "linux"},
        [],
    )

    assert result == []


def test_optional_dependency_requires_selected_extra():
    dependencies = [
        {
            "name": "brotli",
            "normalized_name": "brotli",
            "specifier": ">=1.0",
            "marker": 'extra == "brotli"',
        }
    ]

    without_extra = filter_applicable_dependencies(
        dependencies,
        {"sys_platform": "win32"},
        [],
    )

    with_extra = filter_applicable_dependencies(
        dependencies,
        {"sys_platform": "win32"},
        ["brotli"],
    )

    assert without_extra == []
    assert len(with_extra) == 1
    assert with_extra[0]["name"] == "brotli"
