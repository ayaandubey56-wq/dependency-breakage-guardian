import pytest
from app.services.dependency_parser import parse_package_json
from app.services.dependency_parser import parse_requirements_txt


def test_parse_basic_requirements():
    content = """
    # Application dependencies
    fastapi>=0.110,<1.0
    pydantic==2.8.2
    uvicorn[standard]>=0.30
    """

    dependencies = parse_requirements_txt(content)

    assert len(dependencies) == 3

    assert dependencies[0].name == "fastapi"
    assert set(
    dependencies[0].requested_specifier.split(",")
) == {">=0.110", "<1.0"}

    assert dependencies[1].name == "pydantic"
    assert dependencies[1].requested_specifier == "==2.8.2"

    assert dependencies[2].name == "uvicorn"
    assert dependencies[2].extras == ("standard",)


def test_empty_file_returns_empty_list():
    assert parse_requirements_txt("") == []


def test_invalid_requirement_has_a_clear_error():
    with pytest.raises(ValueError, match="Invalid requirement"):
        parse_requirements_txt("this is not a valid requirement")


def test_unsupported_directive_is_not_silently_ignored():
    with pytest.raises(ValueError, match="Unsupported pip directive"):
        parse_requirements_txt("-r other-requirements.txt")


from app.services.dependency_parser import parse_pyproject_toml


def test_parse_pyproject_main_and_optional_dependencies():
    content = """
    [project]
    name = "demo"
    version = "1.0.0"
    dependencies = [
        "fastapi>=0.110,<1.0",
        "pydantic==2.8.2",
    ]

    [project.optional-dependencies]
    dev = ["pytest>=8", "httpx>=0.27"]
    """

    dependencies = parse_pyproject_toml(content)

    assert len(dependencies) == 4

    assert dependencies[0].name == "fastapi"
    assert dependencies[0].group == "main"
    assert set(
        dependencies[0].requested_specifier.split(",")
    ) == {">=0.110", "<1.0"}

    assert dependencies[1].name == "pydantic"
    assert dependencies[1].group == "main"

    assert dependencies[2].name == "pytest"
    assert dependencies[2].group == "optional:dev"

    assert dependencies[3].name == "httpx"
    assert dependencies[3].group == "optional:dev"


def test_invalid_pyproject_toml_has_clear_error():
    import pytest

    with pytest.raises(
        ValueError,
        match="Invalid pyproject.toml syntax",
    ):
        parse_pyproject_toml("[project\n")


def test_pyproject_without_project_section_is_not_silently_ignored():
    import pytest

    with pytest.raises(
        ValueError,
        match="No \\[project\\] section found",
    ):
        parse_pyproject_toml(
            '[tool.poetry.dependencies]\npython = "^3.11"\n'
        )




def test_parse_package_json_dependency_groups():
    content = """
    {
        "name": "my-frontend",
        "dependencies": {
            "react": "^18.2.0",
            "axios": "~1.7.0"
        },
        "devDependencies": {
            "vite": "^5.0.0"
        },
        "optionalDependencies": {
            "sharp": "file:../sharp"
        },
        "peerDependencies": {
            "@types/node": "^20.0.0"
        }
    }
    """

    dependencies = parse_package_json(content)

    assert len(dependencies) == 5

    assert dependencies[0].name == "react"
    assert dependencies[0].requested_specifier == "^18.2.0"
    assert dependencies[0].group == "main"
    assert dependencies[0].ecosystem == "javascript"

    assert dependencies[1].name == "axios"
    assert dependencies[2].group == "dev"

    assert dependencies[3].name == "sharp"
    assert dependencies[3].requested_specifier == "file:../sharp"
    assert dependencies[3].group == "optional"

    assert dependencies[4].name == "@types/node"
    assert dependencies[4].group == "peer"


def test_package_json_with_no_dependencies():
    content = """
    {
        "name": "empty-project",
        "version": "1.0.0"
    }
    """

    assert parse_package_json(content) == []


def test_invalid_package_json():
    import pytest

    with pytest.raises(
        ValueError,
        match="Invalid package.json syntax",
    ):
        parse_package_json('{"dependencies": ')


def test_package_json_dependencies_must_be_object():
    import pytest

    content = """
    {
        "dependencies": ["react", "axios"]
    }
    """

    with pytest.raises(
        ValueError,
        match="'dependencies' must be a JSON object",
    ):
        parse_package_json(content)


def test_package_version_must_be_string():
    import pytest

    content = """
    {
        "dependencies": {
            "react": 18
        }
    }
    """

    with pytest.raises(
        ValueError,
        match="must be a string",
    ):
        parse_package_json(content)
