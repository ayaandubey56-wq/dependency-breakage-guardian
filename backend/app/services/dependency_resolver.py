
from packaging.specifiers import SpecifierSet, InvalidSpecifier
from packaging.version import Version, InvalidVersion
from packaging.utils import canonicalize_name


def _normalize_constraints(constraints: dict) -> dict:
    """Normalize package names and validate constraint lists."""

    normalized = {}

    for package, specifiers in constraints.items():
        if not isinstance(package, str) or not package.strip():
            raise ValueError("Package names must be non-empty strings")

        if not isinstance(specifiers, list):
            raise ValueError("Each package must have a constraint list")

        package_key = canonicalize_name(package)

        normalized.setdefault(package_key, [])

        for specifier in specifiers:
            if not isinstance(specifier, str):
                raise ValueError("Constraints must be strings")

            try:
                SpecifierSet(specifier)
            except InvalidSpecifier as exc:
                raise ValueError(
                    f"Invalid constraint for {package}: {specifier}"
                ) from exc

            if specifier not in normalized[package_key]:
                normalized[package_key].append(specifier)

    return normalized


def _normalize_candidates(available_versions: dict) -> dict:
    """Normalize package names and sort candidate versions newest first."""

    if not isinstance(available_versions, dict):
        raise ValueError("Available versions must be a dictionary")

    normalized = {}

    for package, versions in available_versions.items():
        if not isinstance(package, str) or not package.strip():
            raise ValueError("Package names must be non-empty strings")

        if not isinstance(versions, list):
            raise ValueError("Candidate versions must be lists")

        parsed_versions = []

        try:
            parsed_versions = [Version(version) for version in versions]
        except (InvalidVersion, TypeError) as exc:
            raise ValueError(
                f"Invalid candidate version for {package}"
            ) from exc

        normalized[canonicalize_name(package)] = sorted(
            set(parsed_versions),
            reverse=True,
        )

    return normalized


def _normalize_dependencies(dependencies_by_version: dict) -> dict:
    """
    Expected structure:

    {
        "package-a": {
            "1.0": [
                {"name": "package-b", "specifier": ">=2.0"}
            ]
        }
    }
    """

    if not isinstance(dependencies_by_version, dict):
        raise ValueError("Dependencies must be a dictionary")

    normalized = {}

    for package, releases in dependencies_by_version.items():
        if not isinstance(package, str) or not package.strip():
            raise ValueError("Package names must be non-empty strings")

        if not isinstance(releases, dict):
            raise ValueError("Release dependencies must be dictionaries")

        package_key = canonicalize_name(package)
        normalized[package_key] = {}

        for version, dependencies in releases.items():
            try:
                parsed_version = str(Version(version))
            except (InvalidVersion, TypeError) as exc:
                raise ValueError(
                    f"Invalid release version: {version}"
                ) from exc

            if not isinstance(dependencies, list):
                raise ValueError("Dependencies for a release must be a list")

            normalized_dependencies = []

            for dependency in dependencies:
                if not isinstance(dependency, dict):
                    raise ValueError("Each dependency must be a dictionary")

                name = dependency.get("name")
                specifier = dependency.get("specifier")

                if not isinstance(name, str) or not name.strip():
                    raise ValueError("Dependency must have a valid name")

                if not isinstance(specifier, str):
                    raise ValueError("Dependency must have a specifier")

                try:
                    SpecifierSet(specifier)
                except InvalidSpecifier as exc:
                    raise ValueError(
                        f"Invalid dependency constraint: {specifier}"
                    ) from exc

                normalized_dependencies.append({
                    "name": name,
                    "package": canonicalize_name(name),
                    "specifier": specifier,
                })

            normalized[package_key][parsed_version] = (
                normalized_dependencies
            )

    return normalized



def resolve_with_backtracking(
    root_package: str,
    root_version: str,
    available_versions: dict,
    dependencies_by_version: dict,
    *,
    initial_constraints: dict | None = None,
    max_search_nodes: int = 10000,
) -> dict:
    """
    Resolve package versions using recursive backtracking.

    Dependencies of every assigned package are expanded before
    checking whether the solution is complete.
    """

    if not isinstance(root_package, str) or not root_package.strip():
        raise ValueError("Root package must be a non-empty string")

    try:
        root_version = str(Version(root_version))
    except (InvalidVersion, TypeError) as exc:
        raise ValueError("Invalid root version") from exc

    if (
        not isinstance(max_search_nodes, int)
        or isinstance(max_search_nodes, bool)
        or max_search_nodes < 1
    ):
        raise ValueError("max_search_nodes must be a positive integer")

    candidates = _normalize_candidates(available_versions)
    dependencies = _normalize_dependencies(dependencies_by_version)

    constraints = _normalize_constraints(
        initial_constraints or {}
    )

    root_key = canonicalize_name(root_package)

    # The root version is fixed.
    candidates.setdefault(root_key, [])

    if Version(root_version) not in candidates[root_key]:
        candidates[root_key].append(Version(root_version))

    if root_key not in dependencies:
        raise ValueError("Root package dependency metadata is missing")

    if root_version not in dependencies[root_key]:
        raise ValueError("Root release dependency metadata is missing")

    initial_assignments = {
        root_key: root_version,
    }

    search_nodes = 0
    last_conflict = None
    solution = None

    def satisfies_all(version, package_constraints):
        return all(
            SpecifierSet(specifier).contains(version)
            for specifier in package_constraints
        )

    def search(assignments, base_constraints):
        nonlocal search_nodes, last_conflict, solution

        if search_nodes >= max_search_nodes:
            return False

        search_nodes += 1

        # Rebuild constraints from the currently assigned releases.
        current_constraints = {
            package: list(specifiers)
            for package, specifiers in base_constraints.items()
        }

        # Expand dependencies of EVERY assigned package.
        for package, version_string in assignments.items():

            release_dependencies = dependencies.get(
                package, {}
            ).get(version_string)

            if release_dependencies is None:
                last_conflict = {
                    "package": package,
                    "version": version_string,
                    "reason": "Release dependency metadata unavailable",
                }
                return False

            for dependency in release_dependencies:
                dependency_key = dependency["package"]
                specifier = dependency["specifier"]

                current_constraints.setdefault(
                    dependency_key, []
                )

                if specifier not in current_constraints[dependency_key]:
                    current_constraints[dependency_key].append(
                        specifier
                    )

        # Validate every assigned version against all constraints.
        for package, version_string in assignments.items():

            package_constraints = current_constraints.get(
                package, []
            )

            if not satisfies_all(
                Version(version_string),
                package_constraints,
            ):
                last_conflict = {
                    "package": package,
                    "version": version_string,
                    "constraints": package_constraints,
                    "reason": "Selected version violates constraints",
                }
                return False

        # Find packages that have constraints but no selected version.
        unresolved_packages = [
            package
            for package in current_constraints
            if package not in assignments
        ]

        # A solution is complete only after all assigned packages
        # have been expanded and all resulting constraints satisfied.
        if not unresolved_packages:
            solution = dict(assignments)
            return True

        # Minimum Remaining Values heuristic:
        # Try the package with the fewest compatible candidates first.
        package_options = []

        for package in unresolved_packages:

            package_constraints = current_constraints[package]

            compatible = [
                version
                for version in candidates.get(package, [])
                if satisfies_all(version, package_constraints)
            ]

            if not compatible:
                last_conflict = {
                    "package": package,
                    "constraints": package_constraints,
                    "reason": "No candidate satisfies all constraints",
                    "available_versions": [
                        str(version)
                        for version in candidates.get(package, [])
                    ],
                }
                return False

            package_options.append(
                (len(compatible), package, compatible)
            )

        _, package, compatible_versions = min(
            package_options,
            key=lambda item: item[0],
        )

        # Try candidates newest first.
        for candidate in compatible_versions:

            if search_nodes >= max_search_nodes:
                return False

            next_assignments = dict(assignments)

            next_assignments[package] = str(candidate)

            if search(next_assignments, current_constraints):
                return True

        return False

    resolved = search(
        initial_assignments,
        constraints,
    )

    if resolved:
        return {
            "selected": solution,
            "status": "resolved",
            "conflict": None,
            "search_nodes": search_nodes,
        }

    return {
        "selected": {},
        "status": (
            "search_limit_reached"
            if search_nodes >= max_search_nodes
            else "conflict"
        ),
        "conflict": last_conflict,
        "search_nodes": search_nodes,
    }
