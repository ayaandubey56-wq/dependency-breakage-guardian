
from collections import defaultdict

from packaging.specifiers import SpecifierSet, InvalidSpecifier
from packaging.version import Version, InvalidVersion
from packaging.utils import canonicalize_name



def check_constraints_against_candidates(
    dependency_edges: list[dict],
    available_versions: dict[str, list[str]],
) -> list[dict]:
    """
    Check whether available candidate versions satisfy
    all incoming constraints for each package.
    """

    if not isinstance(dependency_edges, list):
        raise ValueError("Dependency edges must be a list")

    if not isinstance(available_versions, dict):
        raise ValueError("Available versions must be a dictionary")

    constraints = defaultdict(list)

    # Step 1: Group constraints by normalized package name.
    for edge in dependency_edges:
        if not isinstance(edge, dict):
            raise ValueError("Every dependency edge must be a dictionary")

        package = edge.get("target")
        specifier = edge.get("specifier", "")

        if not isinstance(package, str) or not package.strip():
            raise ValueError("Invalid dependency target")

        if not isinstance(specifier, str):
            raise ValueError("Invalid version specifier")

        try:
            parsed_specifier = SpecifierSet(specifier)
        except InvalidSpecifier as exc:
            raise ValueError(
                f"Invalid constraint for {package}: {specifier}"
            ) from exc

        constraints[canonicalize_name(package)].append({
            "source": edge.get("source"),
            "specifier": parsed_specifier,
        })

    # Step 2: Normalize package names and candidate versions.
    normalized_versions = {}

    for package, versions in available_versions.items():
        if not isinstance(package, str) or not package.strip():
            raise ValueError("Invalid package name")

        if not isinstance(versions, list):
            raise ValueError("Available versions must be lists")

        normalized_package = canonicalize_name(package)

        if normalized_package in normalized_versions:
            raise ValueError(
                f"Duplicate normalized package: {package}"
            )

        try:
            normalized_versions[normalized_package] = [
                Version(version) for version in versions
            ]
        except (InvalidVersion, TypeError) as exc:
            raise ValueError(
                f"Invalid available version for {package}"
            ) from exc

    # Step 3: Analyze each package.
    results = []

    for package, requirements in constraints.items():

        # No metadata or no candidate versions means unresolved.
        if (
            package not in normalized_versions
            or not normalized_versions[package]
        ):
            results.append({
                "package": package,
                "status": "unresolved",
                "reason": "Package version metadata is unavailable or contains no candidates",
                "compatible_versions": [],
            })
            continue

        candidates = normalized_versions[package]

        # A candidate must satisfy every incoming constraint.
        compatible_versions = [
            version
            for version in candidates
            if all(
                requirement["specifier"].contains(version)
                for requirement in requirements
            )
        ]

        if not compatible_versions:
            results.append({
                "package": package,
                "status": "conflict",
                "constraints": [
                    {
                        "source": requirement["source"],
                        "specifier": str(requirement["specifier"]),
                    }
                    for requirement in requirements
                ],
                "available_candidates": [
                    str(version) for version in candidates
                ],
                "compatible_versions": [],
            })

        else:
            results.append({
                "package": package,
                "status": "compatible",
                "compatible_versions": [
                    str(version) for version in compatible_versions
                ],
            })

    return results
