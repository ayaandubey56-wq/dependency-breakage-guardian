import re

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from app.schemas import BreakageExplanationRequest


DIRECT_SUPPORT = "direct_support"
RELATED_CONTEXT = "related_context"
NO_SUPPORT = "no_support"


# Language that can explicitly establish a dependency removal.
REMOVAL_TERMS = (
    "removed",
    "remove",
    "dropped",
    "drop",
    "no longer required",
    "no longer depends",
    "no longer depend",
    "not required",
    "dependency removed",
    "dependency dropped",
)


def _contains_package_name(
    content: str,
    package_name: str,
) -> bool:
    """Check for an exact package-name occurrence."""

    normalized_package = canonicalize_name(package_name)

    # Match package names while avoiding partial-word matches.
    pattern = (
        r"(?<![a-zA-Z0-9_.-])"
        + re.escape(package_name)
        + r"(?![a-zA-Z0-9_.-])"
    )

    if re.search(pattern, content, re.IGNORECASE):
        return True

    # Also support normalized package-name spelling.
    normalized_pattern = (
        r"(?<![a-zA-Z0-9_.-])"
        + re.escape(normalized_package)
        + r"(?![a-zA-Z0-9_.-])"
    )

    return bool(
        re.search(normalized_pattern, content, re.IGNORECASE)
    )


def _has_explicit_removal_context(
    content: str,
    package_name: str,
) -> bool:
    """Require the dependency name and removal language in the same text segment."""

    segments = re.split(r"(?<=[.!?])\s+|\n|;", content)

    for segment in segments:
        if (
            _contains_package_name(segment, package_name)
            and any(
                term in segment.lower()
                for term in REMOVAL_TERMS
            )
        ):
            return True

    return False


def _is_within_release_range(
    version: str,
    current_version: str,
    target_version: str,
) -> bool:
    """Check whether an evidence version belongs to the upgrade range."""

    try:
        parsed_version = Version(version)
        parsed_current = Version(current_version)
        parsed_target = Version(target_version)

    except InvalidVersion:
        return False

    return parsed_current <= parsed_version <= parsed_target


def _classify_single_finding(
    request: BreakageExplanationRequest,
    finding,
    document: dict,
) -> dict:
    """Classify one document against one deterministic finding."""

    document_package = document.get("package_name")
    document_version = document.get("version")
    content = document.get("content")

    affected_package = finding.package

    if not isinstance(document_package, str):
        return {
            "classification": NO_SUPPORT,
            "reason": "Document package metadata is missing or invalid.",
        }

    if canonicalize_name(document_package) != canonicalize_name(
        request.package_name
    ):
        return {
            "classification": NO_SUPPORT,
            "reason": "Document belongs to a different package.",
        }

    if not isinstance(document_version, str):
        return {
            "classification": NO_SUPPORT,
            "reason": "Document release version is missing or invalid.",
        }

    if not _is_within_release_range(
        document_version,
        request.current_version,
        request.target_version,
    ):
        return {
            "classification": NO_SUPPORT,
            "reason": "Document version is outside the analyzed upgrade range.",
        }

    if not isinstance(content, str) or not content.strip():
        return {
            "classification": NO_SUPPORT,
            "reason": "Document content is missing or empty.",
        }

    # The document is relevant to the analyzed package and version range.
    if not isinstance(affected_package, str) or not affected_package.strip():
        return {
            "classification": RELATED_CONTEXT,
            "reason": "The affected dependency name is unavailable.",
        }

    if finding.finding_type == "dependency_removed":
        describes_removal = _has_explicit_removal_context(
            content,
            affected_package,
        )

        if describes_removal:
            return {
                "classification": DIRECT_SUPPORT,
                "reason": (
                    "Document mentions the affected dependency "
                    "and describes its removal in the same text segment."
                ),
            }

    # IMPORTANT: Every valid document must receive a classification.
    return {
        "classification": RELATED_CONTEXT,
        "reason": (
            "Document concerns the analyzed package and release range, "
            "but does not explicitly establish this finding."
        ),
    }
def classify_evidence(
    request: BreakageExplanationRequest,
    evidence: list[dict],
) -> list[dict]:
    """
    Classify retrieved evidence against every deterministic finding.

    This is a conservative heuristic. It does not prove runtime impact.
    """

    if not isinstance(request, BreakageExplanationRequest):
        raise ValueError(
            "A valid BreakageExplanationRequest is required."
        )

    if not isinstance(evidence, list):
        raise ValueError("Evidence must be a list.")

    classified_documents = []

    for document in evidence:
        if not isinstance(document, dict):
            raise ValueError(
                "Every evidence item must be a dictionary."
            )

        classified_document = dict(document)
        support_by_finding = []

        for finding in request.findings:
            classification = _classify_single_finding(
                request,
                finding,
                document,
            )

            support_by_finding.append({
                "finding_type": finding.finding_type,
                "affected_package": finding.package,
                **classification,
            })

        classified_document["support_by_finding"] = (
            support_by_finding
        )

        classified_documents.append(classified_document)

    return classified_documents