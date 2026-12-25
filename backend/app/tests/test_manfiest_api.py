
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_upload_requirements_txt():
    content = (
        "fastapi>=0.110,<1.0\n"
        "pydantic==2.8.2\n"
    )

    response = client.post(
        "/manifests/parse",
        files={
            "file": (
                "requirements.txt",
                content,
                "text/plain",
            )
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["dependency_count"] == 2
    assert data["dependencies"][0]["name"] == "fastapi"


def test_upload_package_json():
    content = """
    {
        "dependencies": {
            "react": "^18.2.0"
        }
    }
    """

    response = client.post(
        "/manifests/parse",
        files={
            "file": (
                "package.json",
                content,
                "application/json",
            )
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["dependency_count"] == 1
    assert data["dependencies"][0]["name"] == "react"
    assert data["dependencies"][0]["ecosystem"] == "javascript"


def test_unsupported_manifest():
    response = client.post(
        "/manifests/parse",
        files={
            "file": (
                "package-lock.json",
                "{}",
                "application/json",
            )
        },
    )

    assert response.status_code == 415


def test_invalid_manifest_content():
    response = client.post(
        "/manifests/parse",
        files={
            "file": (
                "package.json",
                '{"dependencies": ',
                "application/json",
            )
        },
    )

    assert response.status_code == 422


def test_manifest_size_limit():
    content = "a" * 1_000_001

    response = client.post(
        "/manifests/parse",
        files={
            "file": (
                "requirements.txt",
                content,
                "text/plain",
            )
        },
    )

    assert response.status_code == 413
