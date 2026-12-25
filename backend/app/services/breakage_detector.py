
from packaging.version import Version, InvalidVersion

from app.services.package_metadata import is_python_version_compatible
from app.services.release_comparator import compare_release_dependencies
from app.services.marker_evaluator import evaluate_environment_marker


class BreakageDetectionError(Exception):
    """Raised when breaking-change analysis receives invalid data."""


def detect_major_version_change(
    current_version: str,
    target_version: str,
) -> dict:
    """Detect whether an upgrade changes the major version."""

    if not isinstance(current_version, str) or not current_version.strip():
        raise BreakageDetectionError(
            "Current version must be a non-empty string"
        )

    if not isinstance(target_version, str) or not target_version.strip():
        raise BreakageDetectionError(
            "Target version must be a non-empty string"
        )

    try:
        current = Version(current_version)
        target = Version(target_version)
    except InvalidVersion as exc:
        raise BreakageDetectionError("Invalid package version") from exc

    if target <= current:
        raise BreakageDetectionError(
            "Target version must be newer than current version"
        )

    major_changed = current.major != target.major

    return {
        "finding_type": "major_version_change",
        "current_version": str(current),
        "target_version": str(target),
        "current_major": current.major,
        "target_major": target.major,
        "detected": major_changed,
        "risk": "elevated" if major_changed else "normal",
        "description": (
            "The upgrade changes the major version. "
            "This may introduce backward-incompatible changes."
            if major_changed
            else "No major version change was detected."
        ),
    }


def detect_python_compatibility_change(
    current_requires_python: str | None,
    target_requires_python: str | None,
    python_version: str,
) -> dict:
    """Detect compatibility changes for the project's Python version."""

    try:
        current_compatible = is_python_version_compatible(
            current_requires_python,
            python_version,
        )
        target_compatible = is_python_version_compatible(
            target_requires_python,
            python_version,
        )
    except ValueError as exc:
        raise BreakageDetectionError(
            f"Could not evaluate Python compatibility: {exc}"
        ) from exc

    if current_compatible and not target_compatible:
        risk = "high"
        detected = True
        description = (
            f"The current release supports Python {python_version}, "
            "but the target release does not."
        )
    elif not current_compatible and target_compatible:
        risk = "low"
        detected = True
        description = (
            f"The target release adds compatibility with "
            f"Python {python_version}."
        )
    else:
        risk = "normal"
        detected = False
        description = (
            f"No compatibility change affecting Python "
            f"{python_version} was detected."
        )

    return {
        "finding_type": "python_compatibility_change",
        "python_version": python_version,
        "current_requires_python": current_requires_python,
        "target_requires_python": target_requires_python,
        "current_compatible": current_compatible,
        "target_compatible": target_compatible,
        "detected": detected,
        "risk": risk,
        "description": description,
    }


def filter_applicable_dependencies(
    dependencies: list[dict],
    environment: dict[str, str],
    extras: list[str],
) -> list[dict]:
    """
    Keep dependency declarations that apply to the target environment.

    A marker is evaluated for the base installation (extra="") and
    for every explicitly selected extra.
    """

    if not isinstance(dependencies, list):
        raise BreakageDetectionError("Dependencies must be a list")

    applicable = []

    for dependency in dependencies:
        if not isinstance(dependency, dict):
            raise BreakageDetectionError(
                "Each dependency must be a dictionary"
            )

        marker = dependency.get("marker")

        try:
            applies = evaluate_environment_marker(
                marker,
                environment,
                extra="",
            )

            if not applies:
                for selected_extra in extras:
                    if evaluate_environment_marker(
                        marker,
                        environment,
                        extra=selected_extra,
                    ):
                        applies = True
                        break

        except ValueError as exc:
            raise BreakageDetectionError(
                f"Could not evaluate dependency marker: {exc}"
            ) from exc

        if applies:
            applicable.append(dependency)

    return applicable


def analyze_release_breakage(
    package_name: str,
    current_version: str,
    target_version: str,
    current_requires_python: str | None,
    target_requires_python: str | None,
    python_version: str,
    current_dependencies: list[dict],
    target_dependencies: list[dict],
    candidate_versions: dict[str, list[str]] | None = None,
    environment: dict[str, str] | None = None,
    extras: list[str] | None = None,
) -> dict:
    """
    Combine version, Python compatibility, and environment-aware
    dependency comparison into one release breakage report.
    """

    if not isinstance(package_name, str) or not package_name.strip():
        raise BreakageDetectionError("Package name cannot be empty")

    if not isinstance(python_version, str) or not python_version.strip():
        raise BreakageDetectionError("Python version cannot be empty")

    if environment is None:
        environment = {}

    if not isinstance(environment, dict):
        raise BreakageDetectionError("Environment must be a dictionary")

    if extras is None:
        extras = []

    if (
        not isinstance(extras, list)
        or not all(isinstance(item, str) and item.strip() for item in extras)
    ):
        raise BreakageDetectionError(
            "Extras must be a list of non-empty strings"
        )

    # The requested Python version is authoritative.
    target_environment = dict(environment)
    target_environment["python_version"] = python_version

    # 1. Detect major version changes.
    version_finding = detect_major_version_change(
        current_version,
        target_version,
    )

    # 2. Detect Python compatibility changes.
    python_finding = detect_python_compatibility_change(
        current_requires_python,
        target_requires_python,
        python_version,
    )

    # 3. Filter dependencies for the requested target environment.
    filtered_current = filter_applicable_dependencies(
        current_dependencies,
        target_environment,
        extras,
    )
    filtered_target = filter_applicable_dependencies(
        target_dependencies,
        target_environment,
        extras,
    )

    # 4. Compare only applicable declarations.
    try:
        dependency_comparison = compare_release_dependencies(
            filtered_current,
            filtered_target,
            candidate_versions=candidate_versions,
        )
    except ValueError as exc:
        raise BreakageDetectionError(
            f"Dependency comparison failed: {exc}"
        ) from exc

    # 5. Collect findings.
    findings = []

    if version_finding["detected"]:
        findings.append(version_finding)

    if python_finding["detected"]:
        findings.append(python_finding)

    for dependency in dependency_comparison["removed"]:
        findings.append({
            "finding_type": "dependency_removed",
            "package": dependency["name"],
            "risk": "elevated",
            "description": (
                f"A dependency declaration for '{dependency['name']}' "
                "was removed from the target release."
            ),
            "marker": dependency.get("marker"),
            "specifier": dependency.get("specifier", ""),
            "group": dependency.get("group", "main"),
        })

    for dependency in dependency_comparison["changed"]:
        current = dependency["current"]
        target = dependency["target"]

        findings.append({
            "finding_type": "dependency_constraint_changed",
            "package": dependency["name"],
            "risk": "review_required",
            "description": (
                f"The version constraint for '{dependency['name']}' "
                "has changed from "
                f"'{current.get('specifier', '')}' to "
                f"'{target.get('specifier', '')}'."
            ),
            "marker": current.get("marker"),
            "constraint_impact": dependency["constraint_impact"],
        })

    # 6. Determine overall risk.
    if any(finding["risk"] == "high" for finding in findings):
        overall_risk = "high"
    elif any(
        finding["risk"] in ("elevated", "review_required")
        for finding in findings
    ):
        overall_risk = "medium"
    else:
        overall_risk = "low"

    return {
        "package": package_name,
        "current_version": current_version,
        "target_version": target_version,
        "python_version": python_version,
        "overall_risk": overall_risk,
        "finding_count": len(findings),
        "findings": findings,
        "dependency_comparison": dependency_comparison,
    }
