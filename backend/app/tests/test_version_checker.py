
import pytest

from app.services.version_checker import (
    satisfies_version_constraint,
)


def test_version_inside_range():
    assert satisfies_version_constraint(
        ">=0.110,<1.0",
        "0.115.0",
    ) is True


def test_version_outside_range():
    assert satisfies_version_constraint(
        ">=0.110,<1.0",
        "1.0.0",
    ) is False


def test_exact_version_match():
    assert satisfies_version_constraint(
        "==2.8.2",
        "2.8.2",
    ) is True


def test_exact_version_mismatch():
    assert satisfies_version_constraint(
        "==2.8.2",
        "2.9.0",
    ) is False


def test_invalid_specifier():
    with pytest.raises(ValueError):
        satisfies_version_constraint(
            ">>2.0",
            "2.5.0",
        )


def test_invalid_candidate_version():
    with pytest.raises(ValueError):
        satisfies_version_constraint(
            ">=2.0",
            "not-a-version",
        )
