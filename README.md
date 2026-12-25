# Dependency Breakage Guardian

A Python dependency intelligence tool that combines deterministic release comparison, package metadata, pgvector-backed release-note retrieval, and Groq-generated explanations.

The deterministic analyzer is the source of truth for detected dependency changes. RAG evidence provides context for interpretation; it does not override deterministic findings. If retrieval or the LLM is unavailable, the deterministic report remains available.

## What is included

- Python package release comparison and dependency-change detection.
- Dependency resolution and environment-marker evaluation.
- Manifest parsing and project storage through FastAPI.
- Official PyPI/GitHub release-note discovery and ingestion.
- Sentence Transformer embeddings stored in PostgreSQL with pgvector.
- Evidence filtering and support classification.
- Optional Groq explanations with structured output and failure handling.
- React + Vite dashboard for projects, manifests, release analysis, findings, and evidence.

## Architecture

```text
React + Vite
    |
    | HTTP
    v
FastAPI
    |
    +--> Deterministic release analysis
    |        |
    |        +--> PyPI metadata / dependency comparison
    |
    +--> RAG evidence retrieval
    |        |
    |        +--> Sentence Transformers (384-d embeddings)
    |        +--> PostgreSQL + pgvector
    |
    +--> Groq explanation (optional)
             |
             +--> Evidence assessment + deterministic findings
```

## Requirements

- Python 3.11 or newer.
- Node.js 20.19+ (or a compatible current LTS release) and npm.
- Docker Desktop / Docker Engine with Compose.
- A Groq API key for AI explanations. Deterministic analysis and RAG ingestion/retrieval do not require a Groq key.

## First-time setup (Windows PowerShell)

Run commands from the repository root unless the command says otherwise.

### 1. Configure environment

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set a strong local PostgreSQL password. Add `GROQ_API_KEY` if you want AI explanations. Do not commit `.env`.

### 2. Start PostgreSQL with pgvector

```powershell
docker compose up -d db
docker compose ps
```

The database uses a named Docker volume (`postgres_data`) so data persists between container restarts. Do not use `docker compose down -v` unless you intentionally want to delete the database volume.

### 3. Install and migrate the backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m alembic upgrade head
```

The first Alembic revision creates the application tables and enables the pgvector extension; the next revision adds the RAG chunk identity constraint.

Start the API in this terminal:

```powershell
uvicorn app.main:app --reload
```

API documentation is available at `http://127.0.0.1:8000/docs`.

The first RAG operation downloads the `all-MiniLM-L6-v2` embedding model. Allow additional time and disk space on that first run.

### 4. Install and start the frontend

Open a second PowerShell terminal from the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`). During development, Vite proxies `/api/*` to `http://127.0.0.1:8000/*`.

If the backend runs at another address, set `DBG_API_TARGET` before starting Vite:

```powershell
$env:DBG_API_TARGET = "http://127.0.0.1:8000"
npm run dev
```

For a separately hosted frontend, set `VITE_API_BASE_URL` to the API base URL and configure explicit CORS origins in FastAPI before deployment.

## Tests and production build

Backend tests (run from `backend` with the virtual environment active):

```powershell
python -m pytest -q
```

Frontend production build (run from `frontend`):

```powershell
npm ci
npm run build
```

## Main workflow

1. Create a project in the dashboard.
2. Upload a supported manifest (`requirements.txt`, `pyproject.toml`, or `package.json`) to store its dependency inventory.
3. Open Release Analysis and provide a package, current version, target version, and Python version.
4. Review deterministic findings separately from the AI-assessed risk.
5. Inspect retrieved release-note evidence and its support classification.

The manifest upload currently inventories dependencies; it does not automatically infer installed versions or launch a release comparison for every dependency.

## Status semantics

- `completed`: the corresponding operation completed.
- `no_relevant_evidence`: retrieval ran but did not find evidence meeting the filters.
- `unavailable`: the operation failed; deterministic findings are preserved.
- `skipped_no_findings`: no deterministic findings existed, so RAG and AI were intentionally skipped.

`overall_risk` is the deterministic engine's risk result. `ai_explanation.risk_level` is a separate AI interpretation and must not replace the deterministic risk.

## Configuration

| Variable | Purpose |
|---|---|
| `POSTGRES_DB` | PostgreSQL database name |
| `POSTGRES_USER` | PostgreSQL user |
| `POSTGRES_PASSWORD` | PostgreSQL password |
| `POSTGRES_HOST` | Database host (defaults to `127.0.0.1`) |
| `POSTGRES_PORT` | Database port (defaults to `5432`) |
| `GROQ_API_KEY` | Optional Groq API key for AI explanations |
| `DBG_API_TARGET` | Optional Vite development proxy target |
| `VITE_API_BASE_URL` | Optional separately hosted API base URL |

## Current scope and limitations

- Python dependency analysis is the primary supported workflow; `package.json` parsing is manifest inventory only, not a full npm release analyzer.
- RAG ingestion currently discovers GitHub release sources from PyPI project metadata and fetches official GitHub Releases API notes. It does not crawl arbitrary documentation sites.
- Evidence support labels are conservative text-based assessments, not proof of runtime compatibility.
- Deployment, authentication, multi-user access control, and production observability are not included in this local portfolio setup.

## Security notes

- Keep `.env`, database credentials, and API keys out of Git.
- Do not expose PostgreSQL's port publicly.
- Treat release-note content as untrusted input; the AI prompt explicitly constrains its role.
- Review generated recommendations before applying dependency changes.


## Application Screenshots

### Dashboard
Overview of tracked projects, release analysis activity, and system health.

![Dashboard](docs/screenshots/dashboard.png)

### Project Management
Organize dependency manifests and repository context across projects.

![Projects](docs/screenshots/project.png)

### Manifest Explorer
Upload and inspect supported dependency manifests, including `requirements.txt`, `pyproject.toml`, and `package.json`.

![Manifest Explorer](docs/screenshots/manifest.png)

### Release Analysis
Compare package versions and inspect the deterministic analysis pipeline, evidence retrieval, and AI interpretation.

![Release Analysis](docs/screenshots/release-analysis.png)

### Analysis Report
View detected dependency changes, deterministic risk, retrieved evidence, AI assessment, and recommended next steps.

![Final Analysis Report](docs/screenshots/final-result.png)


## System Architecture

Dependency Breakage Guardian follows a layered architecture combining deterministic dependency analysis, evidence retrieval, and AI-assisted interpretation.

The deterministic engine is the source of truth. RAG provides supporting release context, while the AI layer explains findings without overriding deterministic risk assessments.

See the [detailed architecture documentation](docs/architecture.md) for the component diagram and end-to-end analysis flow.

### Architecture Overview

See the [architecture documentation](docs/architecture.md) for the Mermaid component diagram, system design, and end-to-end analysis flow.