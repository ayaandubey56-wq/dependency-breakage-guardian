
import pytest

from app.services.constraint_analyzer import (
    ConstraintAnalysisError,
    analyze_constraint_impact,
)


VERSIONS = ["2.20", "2.22", "2.25", "2.28"]


def test_more_restrictive_constraint():
    result = analyze_constraint_impact(
        ">=2.20",
        ">=2.25",
        VERSIONS,
    )

    assert result["impact"] == "more_restrictive"
    assert result["removed_candidates"] == ["2.20", "2.22"]
    assert result["added_candidates"] == []


def test_less_restrictive_constraint():
    result = analyze_constraint_impact(
        ">=2.25",
        ">=2.20",
        VERSIONS,
    )

    assert result["impact"] == "less_restrictive"
    assert result["added_candidates"] == ["2.20", "2.22"]
    assert result["removed_candidates"] == []


def test_unchanged_constraint():
    result = analyze_constraint_impact(
        ">=2.20",
        ">=2.20",
        VERSIONS,
    )

    assert result["impact"] == "unchanged_on_candidates"
    assert result["removed_candidates"] == []
    assert result["added_candidates"] == []


def test_incomparable_constraints():
    result = analyze_constraint_impact(
        "<2.25",
        ">=2.22",
        VERSIONS,
    )

    assert result["impact"] == "incomparable_on_candidates"
    assert result["removed_candidates"] == ["2.20"]
    assert result["added_candidates"] == ["2.25", "2.28"]


def test_empty_candidate_list():
    result = analyze_constraint_impact(
        ">=2.20",
        ">=2.25",
        [],
    )

    assert result["impact"] == "insufficient_data"


def test_invalid_specifier():
    with pytest.raises(ConstraintAnalysisError):
        analyze_constraint_impact(
            "this-is-invalid",
            ">=2.25",
            VERSIONS,
        )


def test_invalid_candidate_version():
    with pytest.raises(ConstraintAnalysisError):
        analyze_constraint_impact(
            ">=2.20",
            ">=2.25",
            ["2.20", "not-a-version"],
        )
