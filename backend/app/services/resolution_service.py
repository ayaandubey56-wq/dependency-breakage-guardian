
from packaging.utils import canonicalize_name
from packaging.version import Version, InvalidVersion

from app.services.dependency_discovery import extract_release_dependencies
from app.services.marker_evaluator import evaluate_environment_marker
from app.services.package_metadata import (
    fetch_package_release_metadata,
    discover_compatible_releases,
)
from app.services.dependency_resolver import resolve_with_backtracking


async def resolve_package_dependencies(
    root_package: str,
    root_version: str,
    python_version: str,
    *,
    client=None,
    max_versions: int = 20,
    max_packages: int = 100,
    max_search_nodes: int = 10000,
    environment: dict[str, str] | None = None,
) -> dict:
    """
    Discover PyPI release metadata and resolve the dependency graph
    using the backtracking resolver.

    Candidate versions are restricted by Python compatibility.
    Dependency constraints are handled by the resolver.
    """

    # 1. Validate basic inputs.
    if not isinstance(root_package, str) or not root_package.strip():
        raise ValueError("Root package must be a non-empty string")

    if not isinstance(root_version, str) or not root_version.strip():
        raise ValueError("Root version must be a non-empty string")

    if not isinstance(python_version, str) or not python_version.strip():
        raise ValueError("Python version must be a non-empty string")

    try:
        Version(root_version)
        Version(python_version)
    except InvalidVersion as exc:
        raise ValueError("Invalid root or Python version") from exc

    if (
        not isinstance(max_versions, int)
        or isinstance(max_versions, bool)
        or max_versions < 1
    ):
        raise ValueError("max_versions must be a positive integer")

    if (
        not isinstance(max_packages, int)
        or isinstance(max_packages, bool)
        or max_packages < 1
    ):
        raise ValueError("max_packages must be a positive integer")

    if environment is not None:
        if not isinstance(environment, dict):
            raise ValueError("Environment must be a dictionary")

        if not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in environment.items()
        ):
            raise ValueError("Environment keys and values must be strings")

    # The explicitly supplied Python version takes priority.
    marker_environment = dict(environment or {})
    marker_environment["python_version"] = python_version

    # 2. Prepare the resolver's input structures.
    root_key = canonicalize_name(root_package)

    available_versions = {
        root_key: [root_version]
    }

    dependencies_by_version = {
        root_key: {}
    }

    # Avoid fetching the same package's candidate metadata repeatedly.
    discovered_packages = {root_key}

    # Cache exact release metadata.
    metadata_cache = {}

    # 3. Fetch and parse the root release.
    root_metadata = await fetch_package_release_metadata(
        root_package,
        root_version,
        client=client,
    )

    metadata_cache[(root_key, root_version)] = root_metadata

    root_release = extract_release_dependencies(root_metadata)

    def applicable_dependencies(release_metadata: dict) -> list[dict]:
        """Keep only dependencies applicable to the target environment."""

        release = extract_release_dependencies(release_metadata)
        applicable = []

        for dependency in release["dependencies"]:
            applies = evaluate_environment_marker(
                dependency["marker"],
                marker_environment,
            )

            if applies:
                applicable.append({
                    "name": dependency["name"],
                    "specifier": dependency["specifier"],
                })

        return applicable

    dependencies_by_version[root_key][root_version] = (
        applicable_dependencies(root_metadata)
    )

    # 4. Discover the transitive dependency candidates.
    queue = []

    for dependency in dependencies_by_version[root_key][root_version]:
        queue.append(dependency["name"])

    while queue:
        package_name = queue.pop(0)
        package_key = canonicalize_name(package_name)

        if package_key in discovered_packages:
            continue

        if len(discovered_packages) >= max_packages:
            raise RuntimeError(
                f"Dependency discovery limit reached: {max_packages}"
            )

        discovered_packages.add(package_key)

        # 5. Find releases compatible with the target Python version.
        candidate_data = await discover_compatible_releases(
            package_name,
            python_version,
            client=client,
            max_versions=max_versions,
        )

        candidate_versions = candidate_data["compatible_versions"]

        available_versions[package_key] = candidate_versions
        dependencies_by_version[package_key] = {}

        # 6. Fetch dependency metadata for every candidate release.
        for candidate_version in candidate_versions:
            cache_key = (package_key, candidate_version)

            if cache_key not in metadata_cache:
                metadata_cache[cache_key] = (
                    await fetch_package_release_metadata(
                        package_name,
                        candidate_version,
                        client=client,
                    )
                )

            release_dependencies = applicable_dependencies(
                metadata_cache[cache_key]
            )

            dependencies_by_version[package_key][candidate_version] = (
                release_dependencies
            )

            # Explore dependencies introduced by this candidate.
            for dependency in release_dependencies:
                child_key = canonicalize_name(dependency["name"])

                if child_key not in discovered_packages:
                    queue.append(dependency["name"])

    # 7. Run the actual backtracking resolver.
    resolution = resolve_with_backtracking(
        root_package=root_package,
        root_version=root_version,
        available_versions=available_versions,
        dependencies_by_version=dependencies_by_version,
        max_search_nodes=max_search_nodes,
    )

    # 8. Return both the resolution and discovery information.
    return {
        "root": {
            "package": root_package,
            "version": root_version,
        },
        "python_version": python_version,
        "resolution": resolution,
        "discovered_packages": sorted(discovered_packages),
        "candidate_versions": available_versions,
    }
