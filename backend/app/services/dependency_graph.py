
from packaging.requirements import Requirement, InvalidRequirement
from packaging.utils import canonicalize_name

from collections import deque


def parse_package_dependencies(
    requires_dist: list[str] | None,
) -> list[dict]:
    """
    Convert PyPI Requires-Dist strings into
    structured dependency declarations.
    """

    if requires_dist is None:
        return []

    if not isinstance(requires_dist, list):
        raise ValueError("Requires-Dist must be a list")

    dependencies = []

    for raw_requirement in requires_dist:

        if not isinstance(raw_requirement, str):
            raise ValueError(
                "Every dependency declaration must be a string"
            )

        try:
            requirement = Requirement(raw_requirement)

        except InvalidRequirement as exc:
            raise ValueError(
                f"Invalid dependency declaration: {raw_requirement}"
            ) from exc

        dependencies.append({
            "name": requirement.name,
            "normalized_name": canonicalize_name(
                requirement.name
            ),
            "specifier": str(requirement.specifier),
            "extras": sorted(requirement.extras),
            "marker": (
                str(requirement.marker)
                if requirement.marker is not None
                else None
            ),
            "url": requirement.url,
            "raw_requirement": raw_requirement,
        })

    return dependencies




def build_dependency_graph(
    package_dependencies: dict[str, list[str]],
) -> dict:
    """
    Build a directed dependency graph from package metadata.

    Nodes represent packages.
    Edges represent dependency relationships.
    """

    if not isinstance(package_dependencies, dict):
        raise ValueError("Package dependencies must be a dictionary")

    nodes = set()
    edges = []

    for package_name, requirements in package_dependencies.items():

        if not isinstance(package_name, str) or not package_name.strip():
            raise ValueError("Invalid package name")

        if not isinstance(requirements, list):
            raise ValueError(
                f"Dependencies for {package_name} must be a list"
            )

        source = canonicalize_name(package_name)
        nodes.add(source)

        parsed_dependencies = parse_package_dependencies(requirements)

        for dependency in parsed_dependencies:
            target = dependency["normalized_name"]

            nodes.add(target)

            edges.append({
                "source": source,
                "target": target,
                "specifier": dependency["specifier"],
                "extras": dependency["extras"],
                "marker": dependency["marker"],
            })

    adjacency_list = {
        node: [] for node in sorted(nodes)
    }

    for edge in edges:
        adjacency_list[edge["source"]].append(edge["target"])

    return {
        "nodes": sorted(nodes),
        "edges": edges,
        "adjacency_list": adjacency_list,
    }



def get_transitive_dependencies(
    graph: dict,
    start_package: str,
) -> list[str]:
    """
    Find all reachable dependencies using BFS.
    The starting package is excluded from the result.
    """

    if not isinstance(graph, dict):
        raise ValueError("Graph must be a dictionary")

    adjacency_list = graph.get("adjacency_list")

    if not isinstance(adjacency_list, dict):
        raise ValueError("Graph must contain an adjacency list")

    if not isinstance(start_package, str) or not start_package.strip():
        raise ValueError("Starting package name is invalid")

    start = canonicalize_name(start_package)

    if start not in adjacency_list:
        raise ValueError(
            f"Package '{start_package}' does not exist in the graph"
        )

    queue = deque([start])
    visited = {start}
    result = []

    while queue:
        current_package = queue.popleft()

        for dependency in adjacency_list[current_package]:

            if dependency not in visited:
                visited.add(dependency)
                result.append(dependency)
                queue.append(dependency)

    return result
