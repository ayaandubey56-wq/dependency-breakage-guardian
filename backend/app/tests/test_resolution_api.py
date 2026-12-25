
import pytest
from fastapi.testclient import TestClient

from app.main import app, resolve_package_dependencies


client = TestClient(app)


def test_resolve_dependencies_success(monkeypatch):
    async def mock_resolver(**kwargs):
        return {
            "root": {
                "package": "requests",
                "version": "2.32.3",
            },
            "python_version": "3.13",
            "resolution": {
                "selected": {
                    "requests": "2.32.3",
                    "urllib3": "2.8.1",
                },
                "status": "resolved",
                "conflict": None,
                "search_nodes": 2,
            },
            "discovered_packages": [
                "requests",
                "urllib3",
            ],
            "candidate_versions": {
                "requests": ["2.32.3"],
                "urllib3": ["2.8.1", "2.7.0"],
            },
        }

    monkeypatch.setattr(
        "app.main.resolve_package_dependencies",
        mock_resolver,
    )

    response = client.post(
        "/dependencies/resolve",
        json={
            "root_package": "requests",
            "root_version": "2.32.3",
            "python_version": "3.13",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["resolution"]["status"] == "resolved"
    assert data["resolution"]["selected"]["requests"] == "2.32.3"
    assert data["resolution"]["selected"]["urllib3"] == "2.8.1"


def test_resolve_dependencies_conflict(monkeypatch):
    async def mock_resolver(**kwargs):
        return {
            "root": {
                "package": "package-a",
                "version": "1.0.0",
            },
            "python_version": "3.13",
            "resolution": {
                "selected": {},
                "status": "conflict",
                "conflict": {
                    "package": "package-b",
                    "constraints": [">=3.0", "<2.0"],
                    "reason": "No candidate satisfies all constraints",
                    "available_versions": ["2.0.0", "1.0.0"],
                },
                "search_nodes": 2,
            },
            "discovered_packages": [
                "package-a",
                "package-b",
            ],
            "candidate_versions": {
                "package-a": ["1.0.0"],
                "package-b": ["2.0.0", "1.0.0"],
            },
        }

    monkeypatch.setattr(
        "app.main.resolve_package_dependencies",
        mock_resolver,
    )

    response = client.post(
        "/dependencies/resolve",
        json={
            "root_package": "package-a",
            "root_version": "1.0.0",
            "python_version": "3.13",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["resolution"]["status"] == "conflict"
    assert data["resolution"]["selected"] == {}
    assert data["resolution"]["conflict"]["package"] == "package-b"



def test_resolve_dependencies_invalid_request():
    response = client.post(
        "/dependencies/resolve",
        json={
            "root_package": "",
            "root_version": "2.32.3",
            "python_version": "3.13",
        },
    )

    assert response.status_code == 422

    data = response.json()
    assert "detail" in data




def test_resolve_dependencies_metadata_failure(monkeypatch):
    async def mock_resolver(**kwargs):
        raise Exception("Package metadata could not be fetched")

    monkeypatch.setattr(
        "app.main.resolve_package_dependencies",
        mock_resolver,
    )

    response = client.post(
        "/dependencies/resolve",
        json={
            "root_package": "nonexistent-package",
            "root_version": "1.0.0",
            "python_version": "3.13",
        },
    )

    assert response.status_code == 502

    data = response.json()
    assert data["detail"] == (
        "Dependency resolution failed due to an external "
        "metadata or processing error."
    )



def test_resolve_dependencies_search_limit(monkeypatch):
    async def mock_resolver(**kwargs):
        return {
            "root": {
                "package": "package-a",
                "version": "1.0.0",
            },
            "python_version": "3.13",
            "resolution": {
                "selected": {},
                "status": "search_limit_reached",
                "conflict": None,
                "search_nodes": 10000,
            },
            "discovered_packages": ["package-a"],
            "candidate_versions": {
                "package-a": ["1.0.0"],
            },
        }

    monkeypatch.setattr(
        "app.main.resolve_package_dependencies",
        mock_resolver,
    )

    response = client.post(
        "/dependencies/resolve",
        json={
            "root_package": "package-a",
            "root_version": "1.0.0",
            "python_version": "3.13",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["resolution"]["status"] == "search_limit_reached"
    assert data["resolution"]["search_nodes"] == 10000
