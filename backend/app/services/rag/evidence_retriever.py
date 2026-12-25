
import math
import re

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from app.schemas import BreakageExplanationRequest
from app.services.rag.document_storage import search_documents


DEFAULT_TOP_K = 5
CANDIDATE_MULTIPLIER = 5
MIN_CANDIDATE_COUNT = 25
MIN_SIMILARITY = 0.25
MAX_EVIDENCE_CHARS = 8000

DEPENDENCY_FINDING_TYPES = {
    "dependency_removed",
    "dependency_added",
    "dependency_changed",
}


def build_retrieval_query(
    request: BreakageExplanationRequest,
) -> str:
    """Build a semantic search query from deterministic findings."""

    finding_context = "\n".join(
        f"{finding.finding_type}: {finding.description}"
        + (
            f" Evidence: {finding.evidence}"
            if finding.evidence
            else ""
        )
        for finding in request.findings
    )

    return (
        f"Package: {request.package_name}\n"
        f"Current version: {request.current_version}\n"
        f"Target version: {request.target_version}\n"
        f"Python version: {request.python_version}\n"
        f"Dependency breakage findings:\n{finding_context}"
    )


def _finding_relevance(
    document: dict,
    request: BreakageExplanationRequest,
) -> float:
    """
    Calculate a small relevance bonus using finding-specific terms.

    This is a ranking heuristic, not proof that a document supports
    a particular finding.
    """

    content = document.get("content", "").lower()

    if not content:
        return 0.0

    bonus = 0.0

    for finding in request.findings:
        finding_type = finding.finding_type

        # Dependency-specific matching.
        affected_package = getattr(finding, "package", None)

        if (
            finding_type in DEPENDENCY_FINDING_TYPES
            and isinstance(affected_package, str)
            and affected_package.strip()
        ):
            package_pattern = (
                r"(?<![a-zA-Z0-9_.-])"
                + re.escape(affected_package.lower())
                + r"(?![a-zA-Z0-9_.-])"
            )

            if re.search(package_pattern, content):
                bonus += 0.10

        # Finding-type context.
        if finding_type == "dependency_removed":
            if any(
                term in content
                for term in (
                    "removed",
                    "drop",
                    "no longer required",
                    "dependency",
                )
            ):
                bonus += 0.03

        elif finding_type == "dependency_changed":
            if any(
                term in content
                for term in (
                    "dependency",
                    "requirement",
                    "version constraint",
                )
            ):
                bonus += 0.03

    return min(bonus, 0.15)


def retrieve_breakage_evidence(
    request: BreakageExplanationRequest,
    *,
    top_k: int = DEFAULT_TOP_K,
) -> list[dict]:
    """
    Retrieve semantically relevant evidence within the analyzed
    package upgrade interval.

    PostgreSQL retrieves a larger candidate set. Python then filters
    by package, version range, similarity, and content validity.

    Finding-specific signals are used to rank the valid candidates.
    """

    if not isinstance(request, BreakageExplanationRequest):
        raise ValueError(
            "A valid BreakageExplanationRequest is required."
        )

    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or top_k <= 0
    ):
        raise ValueError("top_k must be a positive integer.")

    try:
        current_version = Version(request.current_version)
        target_version = Version(request.target_version)
    except InvalidVersion as exc:
        raise ValueError(
            "Current and target versions must be valid versions."
        ) from exc

    if target_version < current_version:
        raise ValueError(
            "Target version cannot be older than current version."
        )

    query = build_retrieval_query(request)

    candidate_limit = max(
        top_k * CANDIDATE_MULTIPLIER,
        MIN_CANDIDATE_COUNT,
    )

    documents = search_documents(
        query,
        top_k=candidate_limit,
        package_name=request.package_name,
    )

    requested_package = canonicalize_name(request.package_name)

    candidates = []

    for document in documents:
        if not isinstance(document, dict):
            continue

        document_package = document.get("package_name")
        document_version = document.get("version")
        content = document.get("content", "")
        similarity = document.get("similarity", 0.0)

        if not isinstance(document_package, str):
            continue

        if canonicalize_name(document_package) != requested_package:
            continue

        if not isinstance(document_version, str):
            continue

        try:
            parsed_document_version = Version(document_version)
        except InvalidVersion:
            continue

        if not (
            current_version
            <= parsed_document_version
            <= target_version
        ):
            continue

        if (
            isinstance(similarity, bool)
            or not isinstance(similarity, (int, float))
            or not math.isfinite(similarity)
            or not 0 <= similarity <= 1
        ):
            continue

        if similarity < MIN_SIMILARITY:
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        relevance_bonus = _finding_relevance(
            document,
            request,
        )

        candidates.append({
            "package_name": document_package,
            "version": document_version,
            "source_url": document.get("source_url"),
            "content": content,
            "similarity": round(float(similarity), 4),
            "_ranking_score": similarity + relevance_bonus,
        })

    # Rank using semantic similarity plus finding-specific relevance.
    candidates.sort(
        key=lambda item: item["_ranking_score"],
        reverse=True,
    )

    evidence = []
    total_chars = 0

    for candidate in candidates[:top_k]:
        remaining_chars = MAX_EVIDENCE_CHARS - total_chars

        if remaining_chars <= 0:
            break

        content = candidate["content"][:remaining_chars]

        evidence.append({
            "package_name": candidate["package_name"],
            "version": candidate["version"],
            "source_url": candidate["source_url"],
            "content": content,
            "similarity": candidate["similarity"],
        })

        total_chars += len(content)

    return evidence
