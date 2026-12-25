import logging
from dataclasses import asdict
from typing import Annotated

from app.services.ai.evidence_classifier import classify_evidence

from app.schemas import (
    BreakageAnalysisRequest,
    BreakageExplanationRequest,
    BreakageExplanation,
)
from app.services.breakage_detector import BreakageDetectionError

from app.services.breakage_analysis_service import (
    analyze_package_release_breakage,
    BreakageAnalysisError,
)

from app.services.ai.breakage_explainer import (
    explain_breakage,
    BreakageExplanationError,
)

from app.services.release_comparison_service import (
    compare_package_releases,
    ReleaseComparisonError,
)
from fastapi import FastAPI, File, HTTPException, UploadFile
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from app.services.resolution_service import (
    resolve_package_dependencies,
)

from app.db import engine, SessionLocal

from app.models import (
    Project,
    ManifestUpload,
    ManifestDependency,
)

from app.schemas import (
    ProjectCreate,
    ProjectRead,
    ManifestParseResponse,
    ManifestUploadRead,
    StoredDependencyRead,
    DependencyResolutionRequest,
    DependencyResolutionResponse,
    ReleaseComparisonRequest,
)

from app.services.manifest_detector import (
    detect_manifest,
    parse_manifest,
)

from app.services.rag.evidence_retriever import (
    retrieve_breakage_evidence,
)

MAX_MANIFEST_SIZE = 1_000_000  # 1 MB

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Dependency Breakage Guardian",
    description="AI-powered dependency analysis and migration.",
    version="0.1.0",
)

async def read_and_parse_manifest(file: UploadFile):
    try:
        filename = (
            (file.filename or "")
            .replace("\\", "/")
            .rsplit("/", maxsplit=1)[-1]
            .lower()
        )

        try:
            manifest_name = detect_manifest(filename)
        except ValueError as exc:
            raise HTTPException(
                status_code=415,
                detail=str(exc),
            ) from exc

        raw_content = await file.read(MAX_MANIFEST_SIZE + 1)

        if len(raw_content) > MAX_MANIFEST_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Manifest exceeds the 1 MB limit.",
            )

        try:
            content = raw_content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=400,
                detail="Manifest must be UTF-8 encoded.",
            ) from exc

        try:
            dependencies = parse_manifest(
                manifest_name,
                content,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

        ecosystem = (
            "javascript"
            if manifest_name == "package.json"
            else "python"
        )

        return manifest_name, ecosystem, dependencies

    finally:
        await file.close()



@app.get("/")
def root():
    return {
        "message": "Dependency Breakage Guardian API",
        "docs": "/docs",
    }


@app.get("/health/db")
def database_health():
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1"))
            result.scalar_one()

        return {
            "status": "ok",
            "database": "connected",
        }

    except SQLAlchemyError as exc:
        logger.exception("Database health check failed")

        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        ) from exc



@app.post(
    "/projects",
    response_model=ProjectRead,
    status_code=201,
)
def create_project(project: ProjectCreate):
    try:
        with SessionLocal.begin() as session:
            new_project = Project(
                name=project.name,
                ecosystem=project.ecosystem,
                repository_url=project.repository_url,
            )

            session.add(new_project)
            session.flush()
            session.refresh(new_project)

        return new_project

    except SQLAlchemyError as exc:
        logger.exception("Failed to create project")

        raise HTTPException(
            status_code=500,
            detail="Could not create project.",
        ) from exc




@app.get("/projects", response_model=list[ProjectRead])
def get_projects():
    try:
        with SessionLocal() as session:
            statement = select(Project).order_by(Project.id)
            projects = session.scalars(statement).all()

        return projects

    except SQLAlchemyError as exc:
        logger.exception("Failed to retrieve projects")

        raise HTTPException(
            status_code=500,
            detail="Could not retrieve projects.",
        ) from exc



@app.post(
    "/manifests/parse",
    response_model=ManifestParseResponse,
)
async def parse_uploaded_manifest(
    file: Annotated[
        UploadFile,
        File(description="Upload a supported dependency manifest"),
    ],
):
    filename, ecosystem, dependencies = (
        await read_and_parse_manifest(file)
    )

    dependency_data = [
        asdict(dependency)
        for dependency in dependencies
    ]

    return ManifestParseResponse(
        filename=filename,
        dependency_count=len(dependency_data),
        dependencies=dependency_data,
    )






@app.post(
    "/projects/{project_id}/manifests",
    response_model=ManifestUploadRead,
    status_code=201,
)
async def upload_project_manifest(
    project_id: int,
    file: Annotated[
        UploadFile,
        File(description="Upload a supported dependency manifest"),
    ],
):
    # First, validate and parse the uploaded file.
    filename, ecosystem, dependencies = (
        await read_and_parse_manifest(file)
    )

    try:
        # Start one transaction for the upload and its dependencies.
        with SessionLocal.begin() as session:

            # Verify that the project exists.
            project = session.get(Project, project_id)

            if project is None:
                raise HTTPException(
                    status_code=404,
                    detail="Project not found.",
                )

            # Create the upload record.
            upload = ManifestUpload(
                project_id=project_id,
                filename=filename,
                ecosystem=ecosystem,
            )

            # Convert parser objects into ORM objects.
            dependency_records = [
                ManifestDependency(
                    name=dependency.name,
                    requested_specifier=(
                        dependency.requested_specifier
                    ),
                    extras=list(dependency.extras),
                    marker=dependency.marker,
                    direct_url=dependency.direct_url,
                    dependency_group=dependency.group,
                )
                for dependency in dependencies
            ]

            # Associate dependencies with this upload.
            upload.dependencies = dependency_records

            # Add the parent and its children to the session.
            session.add(upload)

            # Send pending INSERT statements to PostgreSQL.
            session.flush()

            # Retrieve the database-generated upload timestamp.
            session.refresh(
                upload,
                attribute_names=["uploaded_at"],
            )

            # Build the response while ORM data is available.
            response = ManifestUploadRead(
                id=upload.id,
                project_id=upload.project_id,
                filename=upload.filename,
                ecosystem=upload.ecosystem,
                uploaded_at=upload.uploaded_at,
                dependency_count=len(dependency_records),
                dependencies=[
                    StoredDependencyRead.model_validate(item)
                    for item in dependency_records
                ],
            )

        # Exiting the transaction successfully commits everything.
        return response

    except SQLAlchemyError as exc:
        logger.exception("Failed to save manifest upload")

        raise HTTPException(
            status_code=500,
            detail="Could not save manifest.",
        ) from exc



@app.post(
    "/dependencies/resolve",
    response_model=DependencyResolutionResponse,
)
async def resolve_dependencies(
    request: DependencyResolutionRequest,
):
    try:
        result = await resolve_package_dependencies(
            root_package=request.root_package,
            root_version=request.root_version,
            python_version=request.python_version,
            environment=request.environment,
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("Dependency resolution failed")

        raise HTTPException(
            status_code=502,
            detail="Dependency resolution failed due to an external metadata or processing error.",
        ) from exc


@app.post(
    "/ai/explain-breakage",
    response_model=BreakageExplanation,
)
async def explain_dependency_breakage(
    request: BreakageAnalysisRequest,
):
    try:
        return await explain_breakage(request)

    except BreakageExplanationError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during AI analysis.",
        )


@app.post("/releases/compare")
async def compare_releases(
    request: ReleaseComparisonRequest,
):
    try:
        result = await compare_package_releases(
            package_name=request.package_name,
            current_version=request.current_version,
            target_version=request.target_version,
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except ReleaseComparisonError as exc:
        logger.exception("Release comparison failed")

        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc



@app.post("/releases/analyze-breakage")
async def analyze_breakage(request: BreakageAnalysisRequest):
    try:
        # STEP 1: Run deterministic breakage analysis
        result = await analyze_package_release_breakage(
            package_name=request.package_name,
            current_version=request.current_version,
            target_version=request.target_version,
            python_version=request.python_version,
            environment=request.environment,
            extras=request.extras,
        )

        # STEP 2: Extract deterministic findings
        findings = result.get("findings", [])

        # STEP 3: Skip AI and RAG if no findings exist
        if not findings:
            result["ai_status"] = "skipped_no_findings"
            result["rag_status"] = "skipped_no_findings"
            result["ai_explanation"] = None
            result["evidence"] = []
            result["evidence_count"] = 0
            result["evidence_assessment"] = []
            return result

        # STEP 4: Prepare validated input for the AI
        ai_request = BreakageExplanationRequest(
            package_name=request.package_name,
            current_version=request.current_version,
            target_version=request.target_version,
            python_version=request.python_version,
            findings=findings,
        )

        # STEP 5: Retrieve RAG evidence
        evidence = []

        try:
            evidence = retrieve_breakage_evidence(ai_request)
            result["rag_status"] = (
                "completed" if evidence else "no_relevant_evidence"
            )

        except Exception:
            logger.exception("RAG evidence retrieval failed")
            result["rag_status"] = "unavailable"

        # STEP 6: Expose evidence and support assessment
        result["evidence"] = evidence
        result["evidence_count"] = len(evidence)
        result["evidence_assessment"] = classify_evidence(
            ai_request,
            evidence,
        )

        # STEP 7: Generate AI explanation
        try:
            explanation = await explain_breakage(
                ai_request,
                evidence=evidence,
            )

            result["ai_status"] = "completed"
            result["ai_explanation"] = (
                explanation.model_dump()
                if hasattr(explanation, "model_dump")
                else explanation
            )

        except Exception:
            logger.exception("AI breakage explanation failed")
            result["ai_status"] = "unavailable"
            result["ai_explanation"] = None

        return result

    except (ValueError, BreakageDetectionError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except BreakageAnalysisError as exc:
        logger.exception("Breakage analysis failed")
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc
