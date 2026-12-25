
from packaging.utils import canonicalize_name

from app.services.package_metadata import (
    fetch_package_release_metadata,
    extract_package_details,
    MetadataFetchError,
)

from app.services.dependency_parser import parse_requirements_txt
from app.services.release_comparator import compare_release_dependencies


class ReleaseComparisonError(Exception):
    """Raised when release comparison fails."""


def convert_parsed_dependencies(parsed_dependencies: list) -> list[dict]:
    """
    Convert ParsedDependency objects into the dictionary
    format expected by the release comparator.
    """

    dependencies = []

    for dependency in parsed_dependencies:
        dependencies.append({
            "name": dependency.name,
            "normalized_name": canonicalize_name(dependency.name),
            "specifier": dependency.requested_specifier or "",
            "marker": str(dependency.marker) if dependency.marker else None,
            "extras": list(dependency.extras),
            "direct_url": dependency.direct_url,
            "group": dependency.group,
            "raw_requirement": (
                dependency.name + (dependency.requested_specifier or "")
            ),
        })

    return dependencies

async def compare_package_releases(
    package_name: str,
    current_version: str,
    target_version: str,
    *,
    client=None,
) -> dict:

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package name cannot be empty")

    if not isinstance(current_version, str) or not current_version.strip():
        raise ValueError("Current version cannot be empty")

    if not isinstance(target_version, str) or not target_version.strip():
        raise ValueError("Target version cannot be empty")

    if current_version == target_version:
        raise ValueError("Current and target versions must be different")

    try:
        # Fetch metadata for both releases.
        current_metadata = await fetch_package_release_metadata(
            package_name,
            current_version,
            client=client,
        )

        target_metadata = await fetch_package_release_metadata(
            package_name,
            target_version,
            client=client,
        )

        # Extract dependency requirement strings.
        current_details = extract_package_details(current_metadata)
        target_details = extract_package_details(target_metadata)

        # Parse requirement strings into ParsedDependency objects.
        current_parsed = parse_requirements_txt(
            "\n".join(current_details["dependencies"])
        )

        target_parsed = parse_requirements_txt(
            "\n".join(target_details["dependencies"])
        )

        # Convert parsed objects into comparator-compatible dictionaries.
        current_dependencies = convert_parsed_dependencies(current_parsed)
        target_dependencies = convert_parsed_dependencies(target_parsed)

        # Compare both releases.
        comparison = compare_release_dependencies(
            current_dependencies,
            target_dependencies,
        )

        return {
            "package": package_name,
            "current_version": current_version,
            "target_version": target_version,
            "current_dependency_count": len(current_dependencies),
            "target_dependency_count": len(target_dependencies),
            "comparison": comparison,
        }

    except MetadataFetchError as exc:
        raise ReleaseComparisonError(str(exc)) from exc
