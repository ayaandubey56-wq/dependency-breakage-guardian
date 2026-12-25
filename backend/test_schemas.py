from app.schemas import (
    BreakageExplanationRequest,
    BreakageExplanation,
)

request = BreakageExplanationRequest(
    package_name="urllib3",
    current_version="1.26.18",
    target_version="2.0.0",
    python_version="3.11",
    findings=[
        {
            "finding_type": "major_version_change",
            "description": "The target version introduces a major version change.",
            "evidence": "Current version: 1.26.18, target version: 2.0.0"
        }
    ]
)

print(request.model_dump())

response = BreakageExplanation(
    risk_level="high",
    summary="The upgrade requires additional compatibility checks.",
    explanations=[
        {
            "finding_type": "major_version_change",
            "explanation": "Major version changes can introduce breaking changes."
        }
    ],
    recommendations=[
        "Review the release notes.",
        "Run the project's test suite."
    ]
)

print(response.model_dump())