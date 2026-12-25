
import json

from pydantic import ValidationError
from app.services.ai.evidence_classifier import classify_evidence

from app.schemas import (
    BreakageExplanationRequest,
    BreakageExplanation,
)

from app.services.ai.llm_service import generate_response

from app.services.ai.prompts import (
    BREAKAGE_EXPLANATION_SYSTEM_PROMPT,
)


class BreakageExplanationError(Exception):
    """Raised when the AI generates an invalid explanation."""


BREAKAGE_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "breakage_explanation",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "risk_level": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                },
                "summary": {
                    "type": "string",
                },
                "explanations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "finding_type": {
                                "type": "string",
                            },
                            "explanation": {
                                "type": "string",
                            },
                        },
                        "required": [
                            "finding_type",
                            "explanation",
                        ],
                        "additionalProperties": False,
                    },
                },
                "recommendations": {
                    "type": "array",
                    "items": {
                        "type": "string",
                    },
                },
            },
            "required": [
                "risk_level",
                "summary",
                "explanations",
                "recommendations",
            ],
            "additionalProperties": False,
        },
    },
}


def _build_explanation_prompt(
    request: BreakageExplanationRequest,
    evidence: list[dict] | None = None,
) -> str:
    """Combine deterministic findings with retrieved RAG evidence."""

    if evidence is None:
        evidence = []

    if not isinstance(evidence, list):
        raise ValueError("Evidence must be a list.")

    if len(evidence) > 5:
        raise ValueError("A maximum of 5 evidence documents is allowed.")

    validated_evidence = []

    for item in evidence:
        if not isinstance(item, dict):
            raise ValueError("Every evidence item must be a dictionary.")

        required_fields = {
            "package_name",
            "version",
            "source_url",
            "content",
            "similarity",
        }

        if not required_fields.issubset(item):
            raise ValueError("Evidence item is missing required fields.")

        if not isinstance(item["content"], str):
            raise ValueError("Evidence content must be a string.")

        if not isinstance(item["version"], str):
            raise ValueError("Evidence version must be a string.")

        if not isinstance(item["package_name"], str):
            raise ValueError("Evidence package name must be a string.")

        if item["source_url"] is not None and not isinstance(
            item["source_url"], str
        ):
            raise ValueError("Evidence source URL must be a string or None.")

        similarity = item["similarity"]

        if (
            isinstance(similarity, bool)
            or not isinstance(similarity, (int, float))
            or not 0 <= similarity <= 1
        ):
            raise ValueError("Evidence similarity must be between 0 and 1.")

        validated_evidence.append(item)

    evidence_assessment = classify_evidence(
    request,
    validated_evidence,
)

    payload = {
    "analysis": request.model_dump(mode="json"),
    "retrieved_evidence": validated_evidence,
    "evidence_assessment": evidence_assessment,
}

    return json.dumps(payload, indent=2)


async def explain_breakage(
    request: BreakageExplanationRequest,
    *,
    evidence: list[dict] | None = None,
) -> BreakageExplanation:
    """
    Generate a dependency breakage explanation using
    deterministic findings and optional retrieved RAG evidence.
    """

    user_prompt = _build_explanation_prompt(
        request,
        evidence,
    )

    response = await generate_response(
        prompt=user_prompt,
        system_prompt=BREAKAGE_EXPLANATION_SYSTEM_PROMPT,
        response_format=BREAKAGE_RESPONSE_FORMAT,
    )

    try:
        response_data = json.loads(response)

    except json.JSONDecodeError as exc:
        raise BreakageExplanationError(
            "The AI returned invalid JSON."
        ) from exc

    try:
        explanation = BreakageExplanation.model_validate(
            response_data
        )

    except ValidationError as exc:
        raise BreakageExplanationError(
            "The AI response does not match the expected schema."
        ) from exc

    return explanation
