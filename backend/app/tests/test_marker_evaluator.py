
import pytest

from app.services.marker_evaluator import (
    evaluate_environment_marker,
)


def test_no_marker():
    assert evaluate_environment_marker(None) is True


def test_empty_marker():
    assert evaluate_environment_marker("   ") is True


def test_python_version_matches():
    result = evaluate_environment_marker(
        'python_version >= "3.10"',
        {"python_version": "3.11"},
    )
    assert result is True


def test_python_version_does_not_match():
    result = evaluate_environment_marker(
        'python_version >= "3.10"',
        {"python_version": "3.9"},
    )
    assert result is False


def test_windows_marker_matches():
    result = evaluate_environment_marker(
        'sys_platform == "win32"',
        {"sys_platform": "win32"},
    )
    assert result is True


def test_windows_marker_does_not_match():
    result = evaluate_environment_marker(
        'sys_platform == "win32"',
        {"sys_platform": "linux"},
    )
    assert result is False


def test_combined_marker():
    result = evaluate_environment_marker(
        'python_version >= "3.10" and sys_platform == "win32"',
        {
            "python_version": "3.11",
            "sys_platform": "win32",
        },
    )
    assert result is True


def test_extra_marker_matches():
    result = evaluate_environment_marker(
        'extra == "security"',
        extra="security",
    )
    assert result is True


def test_extra_marker_does_not_match():
    result = evaluate_environment_marker(
        'extra == "security"',
        extra="docs",
    )
    assert result is False


def test_invalid_marker():
    with pytest.raises(ValueError):
        evaluate_environment_marker(
            'python_version ==== "3.10"'
        )


def test_invalid_environment_type():
    with pytest.raises(ValueError):
        evaluate_environment_marker(
            'python_version >= "3.10"',
            environment="windows",
        )


def test_invalid_environment_values():
    with pytest.raises(ValueError):
        evaluate_environment_marker(
            'python_version >= "3.10"',
            {"python_version": 3.11},
        )



def test_platform_marker_requires_target_environment():
    with pytest.raises(ValueError, match="sys_platform"):
        evaluate_environment_marker(
            'sys_platform == "win32"',
        )


def test_python_marker_does_not_require_platform():
    assert evaluate_environment_marker(
        'python_version >= "3.10"',
        {"python_version": "3.11"},
    ) is True
