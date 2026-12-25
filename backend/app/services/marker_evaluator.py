
from packaging.markers import Marker, InvalidMarker


ENVIRONMENT_VARIABLES = {
    "implementation_name",
    "implementation_version",
    "os_name",
    "platform_machine",
    "platform_python_implementation",
    "platform_release",
    "platform_system",
    "platform_version",
    "python_full_version",
    "python_version",
    "sys_platform",
}


def evaluate_environment_marker(
    marker: str | None,
    environment: dict[str, str] | None = None,
    *,
    extra: str = "",
) -> bool:
    """
    Evaluate a dependency marker against an explicitly supplied
    target environment.

    Missing environment values are not inferred from the backend.
    """

    if marker is None:
        return True

    if not isinstance(marker, str):
        raise ValueError("Environment marker must be a string or None")

    if not marker.strip():
        return True

    if not isinstance(extra, str):
        raise ValueError("Extra must be a string")

    if environment is None:
        environment = {}

    if not isinstance(environment, dict):
        raise ValueError("Environment must be a dictionary")

    if not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in environment.items()
    ):
        raise ValueError("Environment keys and values must be strings")

    try:
        parsed_marker = Marker(marker)

        # Find the standard environment variables referenced
        # in the marker expression.
        required_variables = {
            variable
            for variable in ENVIRONMENT_VARIABLES
            if variable in marker
        }

        missing_variables = (
            required_variables - environment.keys()
        )

        if missing_variables:
            raise ValueError(
                "Missing target environment values for: "
                + ", ".join(sorted(missing_variables))
            )

        # Provide neutral values for variables not referenced.
        marker_environment = {
            variable: ""
            for variable in ENVIRONMENT_VARIABLES
        }

        marker_environment.update(environment)
        marker_environment["extra"] = extra

        return parsed_marker.evaluate(
            environment=marker_environment
        )

    except InvalidMarker as exc:
        raise ValueError(
            f"Invalid environment marker: {marker}"
        ) from exc
