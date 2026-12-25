
from app.services.constraint_analyzer import analyze_constraint_impact


def _declaration_context(dependency: dict) -> tuple:
    """Identify the context in which a dependency is declared."""
    return (
        dependency.get("marker"),
        tuple(sorted(dependency.get("extras") or [])),
        dependency.get("group", "main"),
        dependency.get("direct_url"),
    )


def _declaration_signature(dependency: dict) -> tuple:
    """Identify an exact dependency declaration."""
    return (
        _declaration_context(dependency),
        dependency.get("specifier", ""),
    )


def _validate_dependencies(dependencies: list[dict]) -> None:
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            raise ValueError("Each dependency must be a dictionary")

        name = dependency.get("normalized_name")

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                "Dependency must have a valid normalized_name"
            )


def compare_release_dependencies(
    current_dependencies: list[dict],
    target_dependencies: list[dict],
    candidate_versions: dict[str, list[str]] | None = None,
) -> dict:
    """
    Compare dependency declarations across two releases.

    Multiple declarations of the same package are supported.
    Declarations are matched using their marker, extras, group,
    and direct URL context.
    """

    if not isinstance(current_dependencies, list):
        raise ValueError("Current dependencies must be a list")

    if not isinstance(target_dependencies, list):
        raise ValueError("Target dependencies must be a list")

    if (
        candidate_versions is not None
        and not isinstance(candidate_versions, dict)
    ):
        raise ValueError("candidate_versions must be a dictionary")

    _validate_dependencies(current_dependencies)
    _validate_dependencies(target_dependencies)

    def group_by_name(dependencies):
        grouped = {}

        for dependency in dependencies:
            name = dependency["normalized_name"]
            grouped.setdefault(name, []).append(dependency)

        return grouped

    current_map = group_by_name(current_dependencies)
    target_map = group_by_name(target_dependencies)

    added = []
    removed = []
    changed = []
    unchanged = []

    all_names = sorted(set(current_map) | set(target_map))

    for name in all_names:
        current_items = current_map.get(name, [])
        target_items = target_map.get(name, [])

        unmatched_target = list(target_items)

        # First match exact declarations.
        unmatched_current = []

        for current in current_items:
            match_index = next(
                (
                    index
                    for index, target in enumerate(unmatched_target)
                    if _declaration_signature(current)
                    == _declaration_signature(target)
                ),
                None,
            )

            if match_index is not None:
                unchanged.append(unmatched_target.pop(match_index))
            else:
                unmatched_current.append(current)

        # Match remaining declarations by context.
        # A changed specifier becomes a constraint-change finding.
        remaining_target = list(unmatched_target)
        still_unmatched_current = []

        for current in unmatched_current:
            match_index = next(
                (
                    index
                    for index, target in enumerate(remaining_target)
                    if _declaration_context(current)
                    == _declaration_context(target)
                ),
                None,
            )

            if match_index is None:
                still_unmatched_current.append(current)
                continue

            target = remaining_target.pop(match_index)

            current_specifier = current.get("specifier", "")
            target_specifier = target.get("specifier", "")

            impact = None

            if (
                candidate_versions is not None
                and name in candidate_versions
            ):
                impact = analyze_constraint_impact(
                    current_specifier,
                    target_specifier,
                    candidate_versions[name],
                )

            changed.append({
                "name": name,
                "current": current,
                "target": target,
                "constraint_impact": impact,
            })

        removed.extend(still_unmatched_current)
        added.extend(remaining_target)

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged": unchanged,
        "summary": {
            "added_count": len(added),
            "removed_count": len(removed),
            "changed_count": len(changed),
            "unchanged_count": len(unchanged),
        },
    }
