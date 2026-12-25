
from types import SimpleNamespace

import pytest

from app.services.rag import document_storage
from app.services.rag.document_processor import DocumentChunk



class FakeSession:
    def __init__(self, *, fail_commit=False, results=None):
        self.committed = False
        self.rolled_back = False
        self.fail_commit = fail_commit
        self.results = results or []
        self.executed_statements = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, statement):
        self.executed_statements.append(statement)
        return SimpleNamespace(
            rowcount=2,
            all=lambda: self.results,
        )

    def commit(self):
        if self.fail_commit:
            raise RuntimeError("Database commit failed")
        self.committed = True

    def rollback(self):
        self.rolled_back = True



@pytest.fixture
def sample_chunks():
    return [
        DocumentChunk(
            content="Authentication API was deprecated.",
            package_name="requests",
            version="2.0.0",
            source_url="https://example.com/changelog",
            chunk_index=0,
        ),
        DocumentChunk(
            content="A new authentication method was introduced.",
            package_name="requests",
            version="2.0.0",
            source_url="https://example.com/changelog",
            chunk_index=1,
        ),
    ]


def test_store_documents_success(monkeypatch, sample_chunks):
    fake_session = FakeSession(
    results=[(1,), (2,)]
)

    monkeypatch.setattr(
        document_storage,
        "SessionLocal",
        lambda: fake_session,
    )

    monkeypatch.setattr(
        document_storage,
        "embed_documents",
        lambda texts: [[0.1] * 384 for _ in texts],
    )

    result = document_storage.store_documents(sample_chunks)

    assert result == 2
    assert len(fake_session.executed_statements) == 1
    assert fake_session.committed is True
    assert fake_session.rolled_back is False


def test_store_empty_documents():
    assert document_storage.store_documents([]) == 0


def test_store_rejects_invalid_input():
    with pytest.raises(ValueError):
        document_storage.store_documents("invalid")


def test_store_rejects_invalid_chunk(monkeypatch):
    with pytest.raises(ValueError):
        document_storage.store_documents(["invalid"])


def test_store_rejects_wrong_embedding_count(
    monkeypatch,
    sample_chunks,
):
    monkeypatch.setattr(
        document_storage,
        "embed_documents",
        lambda texts: [[0.1] * 384],
    )

    with pytest.raises(ValueError):
        document_storage.store_documents(sample_chunks)


def test_store_rejects_wrong_embedding_dimension(
    monkeypatch,
    sample_chunks,
):
    monkeypatch.setattr(
        document_storage,
        "embed_documents",
        lambda texts: [[0.1] * 100 for _ in texts],
    )

    with pytest.raises(ValueError):
        document_storage.store_documents(sample_chunks)


def test_store_rolls_back_on_database_failure(
    monkeypatch,
    sample_chunks,
):
    fake_session = FakeSession(fail_commit=True)

    monkeypatch.setattr(
        document_storage,
        "SessionLocal",
        lambda: fake_session,
    )

    monkeypatch.setattr(
        document_storage,
        "embed_documents",
        lambda texts: [[0.1] * 384 for _ in texts],
    )

    with pytest.raises(RuntimeError):
        document_storage.store_documents(sample_chunks)

    assert fake_session.rolled_back is True


def test_search_documents_success(monkeypatch):
    fake_document = SimpleNamespace(
        id=1,
        package_name="requests",
        version="2.0.0",
        source_url="https://example.com/changelog",
        content="Authentication API was deprecated.",
        chunk_index=0,
    )

    fake_session = FakeSession(
        results=[(fake_document, 0.1)]
    )

    monkeypatch.setattr(
        document_storage,
        "SessionLocal",
        lambda: fake_session,
    )

    monkeypatch.setattr(
        document_storage,
        "embed_query",
        lambda query: [0.1] * 384,
    )

    results = document_storage.search_documents(
        "What happened to authentication?",
        top_k=5,
    )

    assert len(results) == 1
    assert results[0]["package_name"] == "requests"
    assert results[0]["similarity"] == pytest.approx(0.9)


def test_search_rejects_empty_query():
    with pytest.raises(ValueError):
        document_storage.search_documents("")


def test_search_rejects_invalid_top_k():
    with pytest.raises(ValueError):
        document_storage.search_documents(
            "authentication",
            top_k=0,
        )


def test_search_rejects_invalid_package_name():
    with pytest.raises(ValueError):
        document_storage.search_documents(
            "authentication",
            package_name=" ",
        )


def test_search_rejects_wrong_query_embedding(monkeypatch):
    monkeypatch.setattr(
        document_storage,
        "embed_query",
        lambda query: [0.1] * 100,
    )

    with pytest.raises(ValueError):
        document_storage.search_documents("authentication")
