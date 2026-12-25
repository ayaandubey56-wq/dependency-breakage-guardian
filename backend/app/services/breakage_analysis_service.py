
from app.services.package_metadata import (
    fetch_package_release_metadata,
    extract_package_details,
    MetadataFetchError,
)

from app.services.dependency_parser import parse_requirements_txt

from app.services.release_comparison_service import (
    convert_parsed_dependencies,
)

from app.services.breakage_detector import analyze_release_breakage


class BreakageAnalysisError(Exception):
    """Raised when release breakage analysis fails."""


async def analyze_package_release_breakage(
    package_name: str,
    current_version: str,
    target_version: str,
    python_version: str,
    environment: dict[str, str] | None = None,
    extras: list[str] | None = None,
    client=None,
) -> dict:
    """
    Fetch two PyPI releases and analyze possible breaking changes
    for a specified target environment and selected extras.
    """

    try:
        # Step 1: Fetch metadata for both releases.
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

        # Step 2: Extract useful package information.
        current_details = extract_package_details(current_metadata)
        target_details = extract_package_details(target_metadata)

        # Step 3: Parse dependencies from both releases.
        current_parsed = parse_requirements_txt(
            "\n".join(current_details["dependencies"])
        )

        target_parsed = parse_requirements_txt(
            "\n".join(target_details["dependencies"])
        )

        # Step 4: Convert parsed dependencies into dictionaries.
        current_dependencies = convert_parsed_dependencies(
            current_parsed
        )

        target_dependencies = convert_parsed_dependencies(
            target_parsed
        )

        # Step 5: Run environment-aware breakage detection.
        result = analyze_release_breakage(
            package_name=package_name,
            current_version=current_version,
            target_version=target_version,
            current_requires_python=current_details["requires_python"],
            target_requires_python=target_details["requires_python"],
            python_version=python_version,
            current_dependencies=current_dependencies,
            target_dependencies=target_dependencies,
            environment=environment,
            extras=extras,
        )

        return result

    except MetadataFetchError as exc:
        raise BreakageAnalysisError(
            f"Could not fetch release metadata: {exc}"
        ) from exc

    except ValueError as exc:
        raise BreakageAnalysisError(
            f"Could not analyze release metadata: {exc}"
        ) from exc
