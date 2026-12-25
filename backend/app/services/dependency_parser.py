
from dataclasses import dataclass
import tomllib
import json

from packaging.requirements import InvalidRequirement, Requirement


@dataclass(frozen=True)
class ParsedDependency:
    name: str
    requested_specifier: str
    extras: tuple[str, ...] = ()
    marker: str | None = None
    direct_url: str | None = None
    group: str = "main"
    ecosystem: str = "python"
    source_manifest: str | None = None


def _parse_requirement(
    raw_requirement: str,
    *,
    context: str,
    group: str = "main",
) -> ParsedDependency:
    """Parse one PEP 508 requirement into our common data model."""

    try:
        requirement = Requirement(raw_requirement)
    except InvalidRequirement as exc:
        raise ValueError(
            f"Invalid requirement in {context}: "
            f"{raw_requirement}"
        ) from exc

    return ParsedDependency(
        name=requirement.name,
        requested_specifier=str(requirement.specifier),
        extras=tuple(sorted(requirement.extras)),
        marker=(
            str(requirement.marker)
            if requirement.marker
            else None
        ),
        direct_url=requirement.url,
        group=group,
    )


def parse_requirements_txt(
    content: str,
) -> list[ParsedDependency]:
    """Parse the supported subset of requirements.txt."""

    dependencies = []

    for line_number, raw_line in enumerate(
        content.splitlines(),
        start=1,
    ):
        line = raw_line.strip()

        if not line or line.startswith("#"):
            continue

        # Remove a conventional whitespace-prefixed inline comment.
        line = line.split(" #", maxsplit=1)[0].strip()

        if not line:
            continue

        # Includes and pip options need dedicated handling.
        if line.startswith("-"):
            raise ValueError(
                f"Unsupported pip directive on line "
                f"{line_number}: {line}"
            )

        dependency = _parse_requirement(
            line,
            context=f"requirements.txt line {line_number}",
        )
        dependencies.append(dependency)

    return dependencies


def parse_pyproject_toml(
    content: str,
) -> list[ParsedDependency]:
    """Parse PEP 621 project dependencies from TOML text."""

    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(
            f"Invalid pyproject.toml syntax: {exc}"
        ) from exc

    project = data.get("project")

    if project is None:
        raise ValueError(
            "No [project] section found. "
            "This parser supports PEP 621 dependencies; "
            "Poetry-specific configuration is not supported yet."
        )

    if not isinstance(project, dict):
        raise ValueError(
            "The [project] section must be a TOML table."
        )

    dependencies = []
    main_requirements = project.get("dependencies", [])

    if not isinstance(main_requirements, list):
        raise ValueError(
            "[project].dependencies must be an array of strings."
        )

    for requirement in main_requirements:
        if not isinstance(requirement, str):
            raise ValueError(
                "Every entry in [project].dependencies "
                "must be a string."
            )

        dependencies.append(
            _parse_requirement(
                requirement,
                context="[project].dependencies",
                group="main",
            )
        )

    optional_dependencies = project.get(
        "optional-dependencies", {}
    )

    if not isinstance(optional_dependencies, dict):
        raise ValueError(
            "[project.optional-dependencies] must be a TOML table."
        )

    for group_name, requirements in optional_dependencies.items():
        if not isinstance(requirements, list):
            raise ValueError(
                f"Optional dependency group '{group_name}' "
                "must contain an array of strings."
            )

        for requirement in requirements:
            if not isinstance(requirement, str):
                raise ValueError(
                    f"Every dependency in optional group "
                    f"'{group_name}' must be a string."
                )

            dependencies.append(
                _parse_requirement(
                    requirement,
                    context=(
                        "[project.optional-dependencies]."
                        f"{group_name}"
                    ),
                    group=f"optional:{group_name}",
                )
            )

    return dependencies





def parse_package_json(
    content: str,
) -> list[ParsedDependency]:
    """Parse supported dependency sections from package.json."""

    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid package.json syntax: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ValueError(
            "package.json root must be a JSON object."
        )

    dependency_sections = {
        "dependencies": "main",
        "devDependencies": "dev",
        "optionalDependencies": "optional",
        "peerDependencies": "peer",
    }

    dependencies = []

    for section_name, group_name in dependency_sections.items():

        section = data.get(section_name, {})

        if not isinstance(section, dict):
            raise ValueError(
                f"'{section_name}' must be a JSON object."
            )

        for package_name, specifier in section.items():

            if (
                not isinstance(package_name, str)
                or not package_name.strip()
            ):
                raise ValueError(
                    f"Invalid package name in '{section_name}'."
                )

            if not isinstance(specifier, str):
                raise ValueError(
                    f"Version specification for "
                    f"'{package_name}' must be a string."
                )

            dependency = ParsedDependency(
                name=package_name,
                requested_specifier=specifier,
                group=group_name,
                ecosystem="javascript",
            )

            dependencies.append(dependency)

    return dependencies
