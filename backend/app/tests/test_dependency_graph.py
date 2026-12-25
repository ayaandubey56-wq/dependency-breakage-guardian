
import pytest

from app.services.dependency_graph import (
    parse_package_dependencies,
)


def test_parse_basic_dependencies():
    result = parse_package_dependencies([
        "pydantic>=2.7.0",
        "starlette>=0.40.0",
    ])

    assert len(result) == 2
    assert result[0]["name"] == "pydantic"
    assert result[0]["specifier"] == ">=2.7.0"


def test_normalize_package_name():
    result = parse_package_dependencies([
        "My_Package>=1.0"
    ])

    assert result[0]["normalized_name"] == "my-package"


def test_parse_dependency_extras():
    result = parse_package_dependencies([
        "uvicorn[standard]>=0.30"
    ])

    assert result[0]["name"] == "uvicorn"
    assert result[0]["extras"] == ["standard"]


def test_parse_environment_marker():
    result = parse_package_dependencies([
        'importlib-metadata>=4.0; python_version<"3.10"'
    ])

    assert result[0]["name"] == "importlib-metadata"
    assert result[0]["marker"] is not None


def test_empty_dependencies():
    assert parse_package_dependencies([]) == []
    assert parse_package_dependencies(None) == []


def test_invalid_dependency_declaration():
    with pytest.raises(ValueError):
        parse_package_dependencies([
            "pydantic >>> invalid"
        ])


def test_non_string_dependency():
    with pytest.raises(ValueError):
        parse_package_dependencies([
            123
        ])



from app.services.dependency_graph import build_dependency_graph


def test_build_basic_dependency_graph():
    graph = build_dependency_graph({
        "fastapi": [
            "pydantic>=2.7",
            "starlette>=0.40",
        ],
        "starlette": [
            "anyio>=3.0",
        ],
    })

    assert "fastapi" in graph["nodes"]
    assert "pydantic" in graph["nodes"]
    assert "starlette" in graph["nodes"]
    assert "anyio" in graph["nodes"]

    assert "pydantic" in graph["adjacency_list"]["fastapi"]
    assert "starlette" in graph["adjacency_list"]["fastapi"]
    assert "anyio" in graph["adjacency_list"]["starlette"]


def test_graph_preserves_version_constraints():
    graph = build_dependency_graph({
        "fastapi": ["pydantic>=2.7"]
    })

    assert graph["edges"][0]["specifier"] == ">=2.7"


def test_graph_normalizes_package_names():
    graph = build_dependency_graph({
        "My_Package": ["Other.Package>=1.0"]
    })

    assert "my-package" in graph["nodes"]
    assert "other-package" in graph["nodes"]


def test_graph_without_dependencies():
    graph = build_dependency_graph({
        "fastapi": []
    })

    assert graph["nodes"] == ["fastapi"]
    assert graph["edges"] == []
    assert graph["adjacency_list"]["fastapi"] == []


def test_invalid_graph_input():
    with pytest.raises(ValueError):
        build_dependency_graph("fastapi")


def test_invalid_dependency_list():
    with pytest.raises(ValueError):
        build_dependency_graph({
            "fastapi": "pydantic>=2.7"
        })




from app.services.dependency_graph import get_transitive_dependencies


def test_bfs_basic_traversal():
    graph = build_dependency_graph({
        "fastapi": [
            "pydantic>=2.7",
            "starlette>=0.40",
        ],
        "starlette": [
            "anyio>=3.0",
        ],
    })

    result = get_transitive_dependencies(graph, "fastapi")

    assert result == [
        "pydantic",
        "starlette",
        "anyio",
    ]


def test_bfs_returns_no_dependencies_for_leaf():
    graph = build_dependency_graph({
        "fastapi": ["pydantic>=2.7"],
        "pydantic": [],
    })

    result = get_transitive_dependencies(graph, "pydantic")

    assert result == []


def test_bfs_handles_circular_dependencies():
    graph = {
        "adjacency_list": {
            "package-a": ["package-b"],
            "package-b": ["package-c"],
            "package-c": ["package-a"],
        }
    }

    result = get_transitive_dependencies(graph, "package-a")

    assert result == ["package-b", "package-c"]


def test_bfs_handles_shared_dependencies():
    graph = {
        "adjacency_list": {
            "package-a": ["package-b", "package-c"],
            "package-b": ["package-d"],
            "package-c": ["package-d"],
            "package-d": [],
        }
    }

    result = get_transitive_dependencies(graph, "package-a")

    assert result == [
        "package-b",
        "package-c",
        "package-d",
    ]


def test_bfs_unknown_package():
    graph = {
        "adjacency_list": {
            "fastapi": ["pydantic"],
            "pydantic": [],
        }
    }

    with pytest.raises(ValueError):
        get_transitive_dependencies(graph, "unknown-package")
