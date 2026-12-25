# Dependency Breakage Guardian — Architecture

## High-level architecture

```mermaid
flowchart TB
    U["Developer"] --> FE["React + Vite Frontend"]

    FE --> API["FastAPI Backend"]

    API --> DB[("PostgreSQL + pgvector")]
    API --> MAN["Manifest ingestion and parsing"]
    API --> META["PyPI metadata and release discovery"]

    MAN --> DET["Deterministic dependency analysis"]
    META --> DET

    DET --> FIND["Structured findings and risk assessment"]
    FIND --> RAG["RAG evidence retrieval"]

    RAG --> SRC["Official release notes and documentation"]
    SRC --> ING["Document ingestion and chunking"]
    ING --> EMB["Sentence Transformers embeddings"]
    EMB --> DB
    DB --> RAG

    RAG --> AI["Groq-powered AI explanation"]
    FIND --> RESP["Analysis response"]
    AI --> RESP
    RESP --> FE

    DB --- STORE["Projects, manifests, analyses, and RAG chunks"]
```

## Analysis flow

1. A developer creates a project or submits a dependency manifest through the frontend.
2. FastAPI validates the request and parses supported manifests.
3. Package metadata and release information are discovered from package sources.
4. The deterministic engine compares dependency and release metadata to identify changes and assess risk.
5. When relevant findings exist, the RAG pipeline retrieves related release-note evidence from PostgreSQL using pgvector similarity search.
6. The AI explanation layer uses the findings and retrieved evidence to produce a grounded interpretation and recommended next steps.
7. The backend returns the structured report to the frontend.

## Architectural principles

- **Deterministic analysis is the source of truth.** AI explanations do not replace or silently override deterministic findings or risk.
- **Evidence-aware interpretation.** Retrieved documents are treated as supporting context; related context is not presented as direct proof.
- **Graceful degradation.** If RAG or AI services are unavailable, deterministic analysis can still provide its findings.
- **Persistent storage.** PostgreSQL stores project data, manifest records, analyses, and RAG document chunks.
- **Explicit scope.** Python dependency analysis is the fully supported analysis path; `package.json` is currently supported for manifest inventory and parsing, not full JavaScript release-breakage analysis.
