
from dataclasses import replace
from collections.abc import Callable
from pathlib import Path

from app.services.dependency_parser import (
    ParsedDependency,
    parse_package_json,
    parse_pyproject_toml,
    parse_requirements_txt,
)


# Define the expected interface for all manifest parsers.
ManifestParser = Callable[
    [str],
    list[ParsedDependency],
]


# Map supported manifest filenames to their parsers.
MANIFEST_PARSERS: dict[str, ManifestParser] = {
    "requirements.txt": parse_requirements_txt,
    "pyproject.toml": parse_pyproject_toml,
    "package.json": parse_package_json,
}


def detect_manifest(filename: str) -> str:
    """Identify a supported manifest from its filename."""

    manifest_name = Path(filename).name.lower()

    if manifest_name not in MANIFEST_PARSERS:
        raise ValueError(
            f"Unsupported manifest: {manifest_name}"
        )

    return manifest_name


def parse_manifest(
    filename: str,
    content: str,
) -> list[ParsedDependency]:
    """Detect and parse a supported dependency manifest."""

    manifest_name = detect_manifest(filename)

    parser = MANIFEST_PARSERS[manifest_name]

    dependencies = parser(content)

    # Add the source filename to every parsed dependency.
    return [
        replace(
            dependency,
            source_manifest=manifest_name,
        )
        for dependency in dependencies
    ]
