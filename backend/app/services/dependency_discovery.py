
from collections import deque

from packaging.specifiers import SpecifierSet, InvalidSpecifier
from packaging.version import Version, InvalidVersion
from packaging.utils import canonicalize_name

from app.services.dependency_graph import parse_package_dependencies
from app.services.marker_evaluator import evaluate_environment_marker
from app.services.package_metadata import (
    fetch_package_release_metadata,
    discover_compatible_releases,
)


# ---------------------------------------------------------
# 1. RELEASE DEPENDENCY EXTRACTION
# ---------------------------------------------------------

def extract_release_dependencies(metadata: dict) -> dict:
    """
    Extract and parse dependencies declared by a specific
    package release.
    """

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a dictionary")

    info = metadata.get("info")

    if not isinstance(info, dict):
        raise ValueError("Metadata must contain a valid info dictionary")

    package_name = info.get("name")
    package_version = info.get("version")

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package metadata must contain a valid name")

    if not isinstance(package_version, str) or not package_version.strip():
        raise ValueError("Package metadata must contain a valid version")

    requires_dist = info.get("requires_dist") or []

    if not isinstance(requires_dist, list):
        raise ValueError("Requires-Dist must be a list")

    dependencies = parse_package_dependencies(requires_dist)

    return {
        "package": package_name,
        "version": package_version,
        "dependencies": dependencies,
    }


# ---------------------------------------------------------
# 2. VERSION SELECTION
# ---------------------------------------------------------

def select_compatible_version(
    candidate_versions: list[str],
    constraints: list[str],
) -> str | None:
    """
    Select the newest candidate satisfying every constraint.

    Returns None if no candidate satisfies all constraints.
    """

    if not isinstance(candidate_versions, list):
        raise ValueError("Candidate versions must be a list")

    if not isinstance(constraints, list):
        raise ValueError("Constraints must be a list")

    try:
        specifier_sets = [
            SpecifierSet(constraint)
            for constraint in constraints
        ]
    except (InvalidSpecifier, TypeError) as exc:
        raise ValueError("Invalid version constraint") from exc

    try:
        parsed_candidates = [
            Version(version)
            for version in candidate_versions
        ]
    except (InvalidVersion, TypeError) as exc:
        raise ValueError("Invalid candidate version") from exc

    compatible_versions = [
        version
        for version in parsed_candidates
        if all(
            specifier.contains(version)
            for specifier in specifier_sets
        )
    ]

    if not compatible_versions:
        return None

    return str(max(compatible_versions))


# ---------------------------------------------------------
# 3. CANDIDATE VERSION CACHE
# ---------------------------------------------------------

async def get_candidate_versions(
    package_name: str,
    python_version: str,
    candidate_versions_cache: dict,
    *,
    client=None,
    max_versions: int = 20,
) -> list[str]:
    """
    Fetch compatible release candidates once per package
    and reuse them during dependency discovery.
    """

    package_key = canonicalize_name(package_name)

    if package_key not in candidate_versions_cache:
        result = await discover_compatible_releases(
            package_name,
            python_version,
            client=client,
            max_versions=max_versions,
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid compatible release response")

        versions = result.get("compatible_versions")

        if not isinstance(versions, list):
            raise ValueError(
                "Compatible release response must contain a version list"
            )

        # Validate candidate versions before caching.
        try:
            for version in versions:
                Version(version)
        except (InvalidVersion, TypeError) as exc:
            raise ValueError("Invalid candidate version returned") from exc

        candidate_versions_cache[package_key] = versions

    return candidate_versions_cache[package_key]


# ---------------------------------------------------------
# 4. BFS DEPENDENCY DISCOVERY
# ---------------------------------------------------------


async def discover_dependency_tree(
    root_package: str,
    root_version: str,
    python_version: str,
    *,
    client=None,
    max_packages: int = 100,
    max_versions: int = 20,
    max_iterations: int = 1000,
    environment: dict[str, str] | None = None,
) -> dict:
    """
    Discover dependencies using an iterative BFS resolver.

    Features:
    - Environment marker evaluation
    - Multiple incoming constraint aggregation
    - Candidate-version caching
    - Reprocessing when selected versions change
    - Replacement of outdated dependency edges
    - Cycle protection
    - Iteration and package limits

    This is not yet a complete backtracking resolver.
    """

    # --------------------------------------------------
    # 1. VALIDATION
    # --------------------------------------------------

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

    for name, value in (
        ("max_packages", max_packages),
        ("max_versions", max_versions),
        ("max_iterations", max_iterations),
    ):
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 1
        ):
            raise ValueError(f"{name} must be a positive integer")

    if environment is not None:
        if not isinstance(environment, dict):
            raise ValueError("Environment must be a dictionary")

        if not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in environment.items()
        ):
            raise ValueError(
                "Environment keys and values must be strings"
            )

    marker_environment = {
        "python_version": python_version,
    }

    if environment is not None:
        marker_environment.update(environment)

    marker_environment["python_version"] = python_version

    # --------------------------------------------------
    # 2. INITIAL STATE
    # --------------------------------------------------

    root_key = canonicalize_name(root_package)

    selected = {
        root_key: {
            "name": root_package,
            "version": root_version,
        }
    }

    queue = deque([(root_package, root_version)])

    # Version currently processed for each package.
    processed_versions = {}

    # Dependencies declared by each selected package version.
    # Replaced whenever that package is processed again.
    source_edges = {}
    names_by_package = {}

    metadata_cache = {}
    candidate_versions_cache = {}

    skipped_dependencies = []
    unresolved = []
    conflicts = []

    iterations = 0
    status = "completed"

    # --------------------------------------------------
    # 3. BFS AND VERSION REPROCESSING
    # --------------------------------------------------

    while queue:

        if iterations >= max_iterations:
            status = "iteration_limit_reached"
            break

        package_name, package_version = queue.popleft()
        package_key = canonicalize_name(package_name)

        current = selected.get(package_key)

        # Ignore obsolete queue entries.
        if current is None or current["version"] != package_version:
            continue

        # Process only when the selected version has changed.
        if processed_versions.get(package_key) == package_version:
            continue

        if (
            package_key not in processed_versions
            and len(processed_versions) >= max_packages
        ):
            status = "limit_reached"
            break

        iterations += 1

        # --------------------------------------------------
        # 4. FETCH RELEASE METADATA
        # --------------------------------------------------

        cache_key = (package_key, package_version)

        if cache_key not in metadata_cache:
            metadata_cache[cache_key] = (
                await fetch_package_release_metadata(
                    package_name,
                    package_version,
                    client=client,
                )
            )

        release = extract_release_dependencies(
            metadata_cache[cache_key]
        )

        # Build fresh edges for this exact package version.
        fresh_edges = []
        fresh_skipped = []
        fresh_unresolved = []

        # --------------------------------------------------
        # 5. EVALUATE DEPENDENCY MARKERS
        # --------------------------------------------------

        for dependency in release["dependencies"]:

            dependency_name = dependency["name"]
            dependency_key = dependency["normalized_name"]
            specifier_string = dependency["specifier"]
            marker = dependency["marker"]

            try:
                applies = evaluate_environment_marker(
                    marker,
                    marker_environment,
                )

            except ValueError as exc:
                fresh_unresolved.append({
                    "package": dependency_key,
                    "specifier": specifier_string,
                    "reason": f"Invalid environment marker: {exc}",
                    "source": package_key,
                })
                continue

            if not applies:
                fresh_skipped.append({
                    "package": dependency_key,
                    "source": package_key,
                    "marker": marker,
                    "reason": "Environment marker does not match",
                })
                continue

            try:
                SpecifierSet(specifier_string)
            except InvalidSpecifier as exc:
                raise ValueError(
                    f"Invalid dependency constraint: {specifier_string}"
                ) from exc

            fresh_edges.append({
                "source": package_key,
                "target": dependency_key,
                "specifier": specifier_string,
                "marker": marker,
                "raw_requirement": dependency["raw_requirement"],
                "dependency_name": dependency_name,

            })

        # Replace old outgoing edges instead of appending.
        source_edges[package_key] = fresh_edges

        # Keep marker results associated with the latest version.
        skipped_dependencies = [
            item
            for item in skipped_dependencies
            if item["source"] != package_key
        ]
        skipped_dependencies.extend(fresh_skipped)

        unresolved = [
            item
            for item in unresolved
            if item.get("source") != package_key
        ]
        unresolved.extend(fresh_unresolved)

        processed_versions[package_key] = package_version

        # --------------------------------------------------
        # 6. RECALCULATE ALL ACTIVE CONSTRAINTS
        # --------------------------------------------------

        while True:

            active_edges = [
                edge
                for package_edges in source_edges.values()
                for edge in package_edges
            ]

            grouped_constraints = collect_dependency_constraints(
                active_edges
            )

            new_selected = {
                root_key: {
                    "name": root_package,
                    "version": root_version,
                }
            }

            new_conflicts = []
            new_unresolved = []

            # Resolve every dependency using all active constraints.
            for dependency_key, details in grouped_constraints.items():

                constraints = details["constraints"]
                sources = details["sources"]

                # Root version is fixed.
                if dependency_key == root_key:
                    if not all(
                        SpecifierSet(constraint).contains(
                            Version(root_version)
                        )
                        for constraint in constraints
                    ):
                        new_conflicts.append({
                            "package": root_key,
                            "selected_version": root_version,
                            "reason": "Root version violates dependency constraints",
                            "constraints": constraints,
                            "sources": sources,
                        })

                    continue

                # Find package name from its incoming edge.
                dependency_edge = next(
                    edge
                    for edge in active_edges
                    if edge["target"] == dependency_key
                )

                dependency_name = dependency_edge["dependency_name"]


                # Use a previously selected display name when available.
                # Use a previously selected display name when available.
                previous = selected.get(dependency_key)

                if previous is not None:
                    dependency_name = previous["name"]

                # Use a previously selected display name when available.
                previous = selected.get(dependency_key)

                if previous is not None:
                    dependency_name = previous["name"]

                # Fetch candidate versions.
                try:
                    candidates = await get_candidate_versions(
                        dependency_name,
                        python_version,
                        candidate_versions_cache,
                        client=client,
                        max_versions=max_versions,
                    )

                except Exception as exc:
                    new_unresolved.append({
                        "package": dependency_key,
                        "reason": str(exc),
                        "constraints": constraints,
                        "sources": sources,
                    })
                    continue

                # Apply all constraints simultaneously.
                try:
                    chosen_version = select_compatible_version(
                        candidates,
                        constraints,
                    )

                except ValueError as exc:
                    new_unresolved.append({
                        "package": dependency_key,
                        "reason": str(exc),
                        "constraints": constraints,
                        "sources": sources,
                    })
                    continue

                if chosen_version is None:
                    new_conflicts.append({
                        "package": dependency_key,
                        "reason": "No candidate satisfies all constraints",
                        "constraints": constraints,
                        "sources": sources,
                        "available_versions": candidates,
                    })
                    continue

                new_selected[dependency_key] = {
                    "name": dependency_name,
                    "version": chosen_version,
                }

            # --------------------------------------------------
            # 7. REMOVE EDGES FROM DESELECTED PACKAGES
            # --------------------------------------------------

            deselected = (
                set(source_edges)
                - set(new_selected)
            )

            if deselected:
                for package in deselected:
                    source_edges.pop(package, None)
                    processed_versions.pop(package, None)

                # Constraints may have changed after removing edges.
                continue

            # No more old outgoing edges need removal.
            break

        # --------------------------------------------------
        # 8. UPDATE SELECTIONS AND QUEUE CHANGED VERSIONS
        # --------------------------------------------------

        previous_selected = selected
        selected = new_selected

        conflicts = new_conflicts
        unresolved = [
            item
            for item in unresolved
            if item.get("source") is not None
        ] + new_unresolved

        for dependency_key, details in selected.items():

            previous = previous_selected.get(dependency_key)

            if (
                previous is None
                or previous["version"] != details["version"]
            ):
                queue.append((
                    details["name"],
                    details["version"],
                ))

            elif (
                processed_versions.get(dependency_key)
                != details["version"]
            ):
                queue.append((
                    details["name"],
                    details["version"],
                ))

    # --------------------------------------------------
    # 9. FINAL GRAPH
    # --------------------------------------------------

    final_edges = [
        edge
        for package_edges in source_edges.values()
        for edge in package_edges
    ]

    final_constraints = collect_dependency_constraints(
        final_edges
    )

    return {
        "root": root_package,
        "nodes": selected,
        "edges": final_edges,
        "constraints": final_constraints,
        "unresolved": unresolved,
        "conflicts": conflicts,
        "skipped_dependencies": skipped_dependencies,
        "visited": list(processed_versions),
        "processed_versions": processed_versions,
        "candidate_versions_cache": candidate_versions_cache,
        "iterations": iterations,
        "status": (
            status
            if status != "completed"
            else (
                "completed"
                if not unresolved and not conflicts
                else "completed_with_issues"
            )
        ),
    }


def collect_dependency_constraints(edges: list[dict]) -> dict:
    """
    Group all incoming version constraints by package.
    """

    if not isinstance(edges, list):
        raise ValueError("Edges must be a list")

    grouped = {}

    for edge in edges:

        if not isinstance(edge, dict):
            raise ValueError("Each edge must be a dictionary")

        target = edge.get("target")
        specifier = edge.get("specifier")
        source = edge.get("source")

        if not isinstance(target, str) or not target.strip():
            raise ValueError("Edge must contain a valid target")

        if not isinstance(specifier, str):
            raise ValueError("Edge must contain a valid specifier")

        if not isinstance(source, str) or not source.strip():
            raise ValueError("Edge must contain a valid source")

        if target not in grouped:
            grouped[target] = {
                "constraints": [],
                "sources": [],
            }

        if specifier not in grouped[target]["constraints"]:
            grouped[target]["constraints"].append(specifier)

        if source not in grouped[target]["sources"]:
            grouped[target]["sources"].append(source)

    return grouped


# ---------------------------------------------------------
# 6. GRAPH-LEVEL VERSION SELECTION
# ---------------------------------------------------------

def resolve_dependency_selections(
    edges: list[dict],
    available_versions: dict[str, list[str]],
) -> dict:
    """
    Select compatible versions for all packages in a graph.

    Uses every incoming constraint for each package.
    """

    if not isinstance(available_versions, dict):
        raise ValueError("Available versions must be a dictionary")

    grouped_constraints = collect_dependency_constraints(edges)

    selected = {}
    conflicts = []
    unresolved = []

    for package, details in grouped_constraints.items():

        candidates = available_versions.get(package)

        if candidates is None:
            unresolved.append({
                "package": package,
                "reason": "Package version metadata is unavailable",
                "constraints": details["constraints"],
                "sources": details["sources"],
            })
            continue

        compatible_version = select_compatible_version(
            candidates,
            details["constraints"],
        )

        if compatible_version is None:
            conflicts.append({
                "package": package,
                "reason": "No candidate satisfies all constraints",
                "constraints": details["constraints"],
                "sources": details["sources"],
                "available_versions": candidates,
            })
            continue

        selected[package] = compatible_version

    return {
        "selected": selected,
        "conflicts": conflicts,
        "unresolved": unresolved,
        "status": (
            "completed"
            if not conflicts and not unresolved
            else "completed_with_issues"
        ),
    }
