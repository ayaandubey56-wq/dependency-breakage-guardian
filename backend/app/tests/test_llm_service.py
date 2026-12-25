
import asyncio

import httpx
import pytest

from app.services.ai.llm_service import (
    generate_response,
    LLMAPIError,
)


def test_generate_response_success(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-api-key")

    def mock_groq(request):
        assert request.headers["Authorization"] == "Bearer test-api-key"

        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "A dependency is an external package."
                        }
                    }
                ]
            },
        )

    async def run_test():
        transport = httpx.MockTransport(mock_groq)

        async with httpx.AsyncClient(transport=transport) as client:
            result = await generate_response(
                "What is a dependency?",
                client=client,
            )

        assert result == "A dependency is an external package."

    asyncio.run(run_test())


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(LLMAPIError, match="not configured"):
        asyncio.run(generate_response("Hello"))


def test_empty_prompt():
    with pytest.raises(ValueError, match="cannot be empty"):
        asyncio.run(generate_response("   "))


def test_groq_http_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-api-key")

    def mock_groq(request):
        return httpx.Response(
            429,
            json={"error": {"message": "Rate limit exceeded"}},
        )

    async def run_test():
        transport = httpx.MockTransport(mock_groq)

        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(LLMAPIError, match="HTTP 429"):
                await generate_response("Hello", client=client)

    asyncio.run(run_test())


def test_malformed_groq_response(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-api-key")

    def mock_groq(request):
        return httpx.Response(
            200,
            json={"unexpected": "response"},
        )

    async def run_test():
        transport = httpx.MockTransport(mock_groq)

        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(LLMAPIError, match="valid response"):
                await generate_response("Hello", client=client)

    asyncio.run(run_test())
