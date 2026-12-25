
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version


class ConstraintAnalysisError(ValueError):
    """Raised when version constraints or candidate versions are invalid."""


def analyze_constraint_impact(
    current_specifier: str,
    target_specifier: str,
    candidate_versions: list[str],
) -> dict:
    """
    Compare two version constraints against a supplied set of versions.

    The result describes the impact only on the supplied candidates.
    It does not prove that one constraint is universally more restrictive.
    """

    if not isinstance(current_specifier, str):
        raise ConstraintAnalysisError(
            "current_specifier must be a string."
        )

    if not isinstance(target_specifier, str):
        raise ConstraintAnalysisError(
            "target_specifier must be a string."
        )

    if not isinstance(candidate_versions, list):
        raise ConstraintAnalysisError(
            "candidate_versions must be a list."
        )

    try:
        current_set = SpecifierSet(current_specifier)
        target_set = SpecifierSet(target_specifier)
    except InvalidSpecifier as exc:
        raise ConstraintAnalysisError(
            f"Invalid version specifier: {exc}"
        ) from exc

    versions = set()

    for candidate in candidate_versions:
        try:
            versions.add(Version(candidate))
        except (InvalidVersion, TypeError) as exc:
            raise ConstraintAnalysisError(
                f"Invalid candidate version: {candidate}"
            ) from exc

    if not versions:
        return {
            "impact": "insufficient_data",
            "current_compatible_versions": [],
            "target_compatible_versions": [],
            "removed_candidates": [],
            "added_candidates": [],
        }

    sorted_versions = sorted(versions)

    current_compatible = [
        version
        for version in sorted_versions
        if current_set.contains(version, prereleases=True)
    ]

    target_compatible = [
        version
        for version in sorted_versions
        if target_set.contains(version, prereleases=True)
    ]

    current_values = set(current_compatible)
    target_values = set(target_compatible)

    removed = sorted(current_values - target_values)
    added = sorted(target_values - current_values)

    if current_values == target_values:
        impact = "unchanged_on_candidates"
    elif target_values < current_values:
        impact = "more_restrictive"
    elif current_values < target_values:
        impact = "less_restrictive"
    else:
        impact = "incomparable_on_candidates"

    return {
        "impact": impact,
        "current_compatible_versions": [
            str(version) for version in current_compatible
        ],
        "target_compatible_versions": [
            str(version) for version in target_compatible
        ],
        "removed_candidates": [
            str(version) for version in removed
        ],
        "added_candidates": [
            str(version) for version in added
        ],
    }
