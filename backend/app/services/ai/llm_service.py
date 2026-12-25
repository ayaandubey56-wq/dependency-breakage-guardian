
import os
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-20b"


class LLMAPIError(Exception):
    """Raised when the LLM API request fails."""


async def generate_response(
    prompt: str,
    *,
    system_prompt: str = "You are a helpful AI assistant.",
    model: str = DEFAULT_MODEL,
    client: httpx.AsyncClient | None = None,
    response_format: dict[str, Any] | None = None,
) -> str:

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise LLMAPIError("GROQ_API_KEY is not configured.")

    if not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }

    if response_format is not None:
        payload["response_format"] = response_format

    try:
        if client is not None:
            response = await client.post(
                GROQ_API_URL,
                headers=headers,
                json=payload,
            )
        else:
            async with httpx.AsyncClient(timeout=30.0) as http_client:
                response = await http_client.post(
                    GROQ_API_URL,
                    headers=headers,
                    json=payload,
                )

        response.raise_for_status()
        data = response.json()

        content = data["choices"][0]["message"]["content"]

        if not isinstance(content, str):
            raise ValueError("Invalid response content.")

        return content

    except httpx.HTTPStatusError as exc:
        try:
            details = exc.response.json()
        except ValueError:
            details = exc.response.text

        raise LLMAPIError(
            f"Groq returned HTTP {exc.response.status_code}: {details}"
        ) from exc

    except (
        httpx.RequestError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        raise LLMAPIError(
            "Could not retrieve a valid response from Groq."
        ) from exc
