
import pytest

from app.services.manifest_detector import (
    detect_manifest,
    parse_manifest,
)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("requirements.txt", "requirements.txt"),
        ("pyproject.toml", "pyproject.toml"),
        ("package.json", "package.json"),
    ],
)
def test_detect_supported_manifests(filename, expected):
    assert detect_manifest(filename) == expected


def test_detect_manifest_from_project_path():
    assert (
        detect_manifest("uploads/my-project/package.json")
        == "package.json"
    )


def test_unsupported_manifest():
    with pytest.raises(ValueError, match="Unsupported manifest"):
        detect_manifest("package-lock.json")


@pytest.mark.parametrize(
    ("filename", "content", "expected_name", "ecosystem"),
    [
        (
            "requirements.txt",
            "fastapi>=0.110",
            "fastapi",
            "python",
        ),
        (
            "pyproject.toml",
            '[project]\ndependencies = ["pydantic>=2"]',
            "pydantic",
            "python",
        ),
        (
            "package.json",
            '{"dependencies": {"react": "^18.2.0"}}',
            "react",
            "javascript",
        ),
    ],
)
def test_parse_manifest_dispatch(
    filename,
    content,
    expected_name,
    ecosystem,
):
    dependencies = parse_manifest(filename, content)

    assert len(dependencies) == 1
    assert dependencies[0].name == expected_name
    assert dependencies[0].ecosystem == ecosystem
    assert dependencies[0].source_manifest == filename
