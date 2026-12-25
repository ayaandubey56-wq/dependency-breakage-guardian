
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import SessionLocal
from app.models import RAGDocument

from app.services.rag.document_processor import DocumentChunk
from app.services.rag.embedding_service import (
    embed_documents,
    embed_query,
)


UNIQUE_CONSTRAINT = "uq_rag_documents_chunk_identity"
EMBEDDING_DIMENSION = 384


def store_documents(chunks: list[DocumentChunk]) -> int:
    """
    Generate embeddings and insert or update document chunks.

    Existing chunks are updated when their content or embedding changes.
    Returns the number of inserted or updated rows.
    """
    if not isinstance(chunks, list):
        raise ValueError("Chunks must be a list.")

    if not chunks:
        return 0

    if not all(isinstance(chunk, DocumentChunk) for chunk in chunks):
        raise ValueError("Every item must be a DocumentChunk.")

    contents = [chunk.content for chunk in chunks]
    embeddings = embed_documents(contents)

    if len(embeddings) != len(chunks):
        raise ValueError("Embedding count does not match chunk count.")

    # Build rows and remove duplicate identities within this batch.
    unique_documents = {}

    for chunk, embedding in zip(chunks, embeddings):
        if len(embedding) != EMBEDDING_DIMENSION:
            raise ValueError(
                f"Embedding must contain exactly {EMBEDDING_DIMENSION} values."
            )

        identity = (
            chunk.package_name,
            chunk.version,
            chunk.source_url,
            chunk.chunk_index,
        )

        unique_documents[identity] = {
            "package_name": chunk.package_name,
            "version": chunk.version,
            "source_url": chunk.source_url,
            "content": chunk.content,
            "chunk_index": chunk.chunk_index,
            "embedding": embedding,
        }

    rows = list(unique_documents.values())

    statement = pg_insert(RAGDocument).values(rows)

    upsert_statement = (
    statement.on_conflict_do_update(
        constraint=UNIQUE_CONSTRAINT,
        set_={
            "content": statement.excluded.content,
            "embedding": statement.excluded.embedding,
        },
    )
    .returning(RAGDocument.id)
)

    with SessionLocal() as session:
        try:
            result = session.execute(upsert_statement)

            affected_rows = len(result.all())

            session.commit()

            return affected_rows

        except Exception:
            session.rollback()
            raise


def search_documents(
    query: str,
    *,
    top_k: int = 5,
    package_name: str | None = None,
) -> list[dict]:
    """
    Retrieve semantically similar document chunks using cosine distance.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k must be a positive integer.")

    if package_name is not None:
        if not isinstance(package_name, str) or not package_name.strip():
            raise ValueError("Package name must be a non-empty string.")

    query_embedding = embed_query(query)

    if len(query_embedding) != EMBEDDING_DIMENSION:
        raise ValueError(
            f"Query embedding must contain {EMBEDDING_DIMENSION} values."
        )

    distance = RAGDocument.embedding.cosine_distance(query_embedding)

    statement = (
        select(RAGDocument, distance.label("distance"))
        .order_by(distance)
        .limit(top_k)
    )

    if package_name is not None:
        statement = statement.where(
            RAGDocument.package_name == package_name
        )

    with SessionLocal() as session:
        results = session.execute(statement).all()

        return [
            {
                "id": document.id,
                "package_name": document.package_name,
                "version": document.version,
                "source_url": document.source_url,
                "content": document.content,
                "chunk_index": document.chunk_index,
                "similarity": 1.0 - float(distance_value),
            }
            for document, distance_value in results
        ]
