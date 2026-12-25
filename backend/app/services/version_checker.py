
from packaging.specifiers import SpecifierSet, InvalidSpecifier
from packaging.version import Version, InvalidVersion


def satisfies_version_constraint(
    requested_specifier: str,
    candidate_version: str,
) -> bool:
    """
    Check whether a candidate version satisfies
    the requested version constraint.
    """

    try:
        specifiers = SpecifierSet(requested_specifier)
        version = Version(candidate_version)

    except (InvalidSpecifier, InvalidVersion) as exc:
        raise ValueError(
            f"Invalid version constraint or candidate version: {exc}"
        ) from exc

    return specifiers.contains(version)
