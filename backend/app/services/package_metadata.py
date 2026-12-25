
from urllib.parse import quote
from packaging.specifiers import SpecifierSet, InvalidSpecifier
from packaging.version import Version, InvalidVersion
import httpx
import asyncio
from packaging.version import Version, InvalidVersion

PYPI_BASE_URL = "https://pypi.org/pypi"


class PackageNotFoundError(Exception):
    """Raised when a package does not exist on PyPI."""


class MetadataFetchError(Exception):
    """Raised when package metadata cannot be retrieved."""


async def fetch_package_metadata(
    package_name: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict:
    """
    Fetch package metadata from the official PyPI JSON API.
    """

    if not package_name or not package_name.strip():
        raise ValueError("Package name cannot be empty")

    encoded_name = quote(package_name.strip(), safe="")
    url = f"{PYPI_BASE_URL}/{encoded_name}/json"

    try:
        if client is not None:
            response = await client.get(url)
        else:
            async with httpx.AsyncClient(
                timeout=10.0
            ) as http_client:
                response = await http_client.get(url)

        response.raise_for_status()

        metadata = response.json()

        if not isinstance(metadata, dict) or not isinstance(
            metadata.get("info"), dict
        ):
            raise MetadataFetchError(
                "PyPI returned an unexpected metadata format"
            )

        return metadata

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise PackageNotFoundError(
                f"Package '{package_name}' was not found on PyPI"
            ) from exc

        raise MetadataFetchError(
            f"PyPI returned HTTP {exc.response.status_code}"
        ) from exc

    except httpx.RequestError as exc:
        raise MetadataFetchError(
            f"Could not connect to PyPI: {exc}"
        ) from exc

    except ValueError as exc:
        raise MetadataFetchError(
            "PyPI returned invalid JSON"
        ) from exc


async def fetch_package_release_metadata(
    package_name: str,
    version: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict:
    """
    Fetch metadata for a specific package release from PyPI.
    """

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package name must be a non-empty string")

    if not isinstance(version, str) or not version.strip():
        raise ValueError("Version must be a non-empty string")

    encoded_name = quote(package_name.strip(), safe="")
    encoded_version = quote(version.strip(), safe="")

    url = f"{PYPI_BASE_URL}/{encoded_name}/{encoded_version}/json"

    try:
        if client is not None:
            response = await client.get(url)
            response.raise_for_status()
            metadata = response.json()

        else:
            async with httpx.AsyncClient(timeout=10.0) as http_client:
                response = await http_client.get(url)
                response.raise_for_status()
                metadata = response.json()

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise ReleaseNotFoundError(
                f"Release {package_name}=={version} was not found on PyPI"
            ) from exc

        raise MetadataFetchError(
            f"PyPI returned HTTP {exc.response.status_code}"
        ) from exc

    except httpx.RequestError as exc:
        raise MetadataFetchError(
            f"Could not connect to PyPI: {exc}"
        ) from exc

    except ValueError as exc:
        raise MetadataFetchError(
            "PyPI returned invalid JSON"
        ) from exc

    if not isinstance(metadata, dict):
        raise MetadataFetchError("Invalid PyPI metadata response")

    info = metadata.get("info")

    if not isinstance(info, dict):
        raise MetadataFetchError("PyPI response does not contain valid package info")

    if not info.get("name") or not info.get("version"):
        raise MetadataFetchError(
            "Package release metadata is missing name or version"
        )

    return metadata


async def fetch_release_metadata_for_versions(
    package_name: str,
    versions: list[str],
    *,
    client: httpx.AsyncClient | None = None,
    max_concurrency: int = 5,
) -> dict[str, dict]:
    """
    Fetch metadata for multiple releases of a package.

    Requests are executed concurrently, with a configurable limit.
    Returns a dictionary mapping version strings to release metadata.
    """

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package name must be a non-empty string")

    if not isinstance(versions, list):
        raise ValueError("Versions must be a list")

    if not isinstance(max_concurrency, int) or isinstance(max_concurrency, bool) or max_concurrency < 1:
        raise ValueError("max_concurrency must be a positive integer")

    if any(
        not isinstance(version, str) or not version.strip()
        for version in versions
    ):
        raise ValueError("Every version must be a non-empty string")

    if len(set(versions)) != len(versions):
        raise ValueError("Duplicate versions are not allowed")

    if not versions:
        return {}

    semaphore = asyncio.Semaphore(max_concurrency)

    async def fetch_one(version: str, http_client: httpx.AsyncClient):
        async with semaphore:
            metadata = await fetch_package_release_metadata(
                package_name,
                version,
                client=http_client,
            )
            return version, metadata

    async def fetch_all(http_client: httpx.AsyncClient):
        tasks = [
            fetch_one(version, http_client)
            for version in versions
        ]

        results = await asyncio.gather(*tasks)

        return {
            version: metadata
            for version, metadata in results
        }

    if client is not None:
        return await fetch_all(client)

    async with httpx.AsyncClient(timeout=10.0) as http_client:
        return await fetch_all(http_client)


def extract_package_details(metadata: dict) -> dict:
    """
    Extract useful package information from raw PyPI metadata.
    """

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a dictionary")

    info = metadata.get("info")

    if not isinstance(info, dict):
        raise ValueError("Metadata must contain an info object")

    name = info.get("name")
    version = info.get("version")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Package name is missing or invalid")

    if not isinstance(version, str) or not version.strip():
        raise ValueError("Package version is missing or invalid")

    requires_python = info.get("requires_python")
    requires_dist = info.get("requires_dist")

    if requires_python is not None and not isinstance(
        requires_python, str
    ):
        raise ValueError("Invalid Python version requirement")

    if requires_dist is not None and (
        not isinstance(requires_dist, list)
        or not all(isinstance(item, str) for item in requires_dist)
    ):
        raise ValueError("Invalid package dependency metadata")

    return {
        "name": name,
        "latest_version": version,
        "requires_python": requires_python,
        "dependencies": requires_dist or [],
    }

class ReleaseNotFoundError(MetadataFetchError):
    """Raised when a requested package release does not exist."""



def extract_available_versions(
    metadata: dict,
    *,
    include_prereleases: bool = False,
    include_yanked: bool = False,
) -> list[str]:
    """
    Extract usable release versions from PyPI package metadata.

    By default, prereleases and yanked releases are excluded.
    """

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a dictionary")

    releases = metadata.get("releases")

    if not isinstance(releases, dict):
        raise ValueError("Metadata must contain a valid releases dictionary")

    available_versions = []

    for version_string, files in releases.items():

        if not isinstance(version_string, str):
            continue

        if not isinstance(files, list) or not files:
            continue

        try:
            parsed_version = Version(version_string)
        except InvalidVersion:
            continue

        # Exclude prereleases and development releases by default.
        if (
            not include_prereleases
            and (parsed_version.is_prerelease or parsed_version.is_devrelease)
        ):
            continue

        # Every distribution file must be yanked for the release
        # to be considered yanked.
        if not include_yanked:
            if not all(
                isinstance(file_info, dict)
                and file_info.get("yanked", False) is True
                for file_info in files
            ):
                pass
            else:
                continue

        available_versions.append(parsed_version)

    # Sort using PEP 440 version ordering, not string ordering.
    available_versions.sort()

    return [str(version) for version in available_versions]



def extract_requires_python(metadata: dict) -> str | None:
    """
    Extract the Requires-Python field from PyPI release metadata.

    Returns None when the package does not declare a Python restriction.
    """

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a dictionary")

    info = metadata.get("info")

    if not isinstance(info, dict):
        raise ValueError("Metadata must contain a valid info dictionary")

    requires_python = info.get("requires_python")

    if requires_python is None or requires_python == "":
        return None

    if not isinstance(requires_python, str):
        raise ValueError("Requires-Python must be a string")

    return requires_python


def is_python_version_compatible(
    requires_python: str | None,
    python_version: str,
) -> bool:
    """
    Check whether a Python interpreter version satisfies
    a package's Requires-Python specification.
    """

    if not isinstance(python_version, str) or not python_version.strip():
        raise ValueError("Python version must be a non-empty string")

    try:
        parsed_python_version = Version(python_version)
    except InvalidVersion as exc:
        raise ValueError(
            f"Invalid Python version: {python_version}"
        ) from exc

    # No declared restriction means we cannot rule out compatibility.
    if requires_python is None or requires_python == "":
        return True

    if not isinstance(requires_python, str):
        raise ValueError("Requires-Python must be a string")

    try:
        specifier = SpecifierSet(requires_python)
    except InvalidSpecifier as exc:
        raise ValueError(
            f"Invalid Requires-Python specification: {requires_python}"
        ) from exc

    return specifier.contains(parsed_python_version)


def filter_versions_by_python(
    release_metadata: dict[str, dict],
    python_version: str,
) -> list[str]:
    """
    Return release versions compatible with the given Python version.

    release_metadata maps version strings to their PyPI metadata responses.
    """

    if not isinstance(release_metadata, dict):
        raise ValueError("Release metadata must be a dictionary")

    compatible_versions = []

    for version_string, metadata in release_metadata.items():

        if not isinstance(version_string, str):
            continue

        try:
            parsed_version = Version(version_string)
        except InvalidVersion:
            continue

        requires_python = extract_requires_python(metadata)

        if is_python_version_compatible(
            requires_python,
            python_version,
        ):
            compatible_versions.append(parsed_version)

    compatible_versions.sort()

    return [str(version) for version in compatible_versions]


async def discover_compatible_releases(
    package_name: str,
    python_version: str,
    *,
    client: httpx.AsyncClient | None = None,
    max_versions: int = 20,
    max_concurrency: int = 5,
    include_prereleases: bool = False,
    include_yanked: bool = False,
) -> dict:
    """
    Discover available releases and filter them by Python compatibility.

    Only the newest max_versions releases are checked.
    """

    if not isinstance(max_versions, int) or isinstance(max_versions, bool) or max_versions < 1:
        raise ValueError("max_versions must be a positive integer")

    # Validate Python version before making network requests.
    is_python_version_compatible(None, python_version)

    # Step 1: Fetch the package's main PyPI metadata.
    package_metadata = await fetch_package_metadata(
        package_name,
        client=client,
    )

    # Step 2: Extract available release versions.
    available_versions = extract_available_versions(
        package_metadata,
        include_prereleases=include_prereleases,
        include_yanked=include_yanked,
    )

    # Step 3: Select the newest releases to inspect.
    versions_to_check = available_versions[-max_versions:]

    if not versions_to_check:
        return {
            "package": package_name,
            "latest_version": package_metadata["info"]["version"],
            "python_version": python_version,
            "available_versions": available_versions,
            "checked_versions": [],
            "compatible_versions": [],
            "release_metadata": {},
        }

    # Step 4: Fetch metadata for the selected releases.
    release_metadata = await fetch_release_metadata_for_versions(
        package_name,
        versions_to_check,
        client=client,
        max_concurrency=max_concurrency,
    )

    # Step 5: Filter releases using Requires-Python.
    compatible_versions = filter_versions_by_python(
        release_metadata,
        python_version,
    )

    return {
        "package": package_name,
        "latest_version": package_metadata["info"]["version"],
        "python_version": python_version,
        "available_versions": available_versions,
        "checked_versions": versions_to_check,
        "compatible_versions": compatible_versions,
        "release_metadata": release_metadata,
    }
