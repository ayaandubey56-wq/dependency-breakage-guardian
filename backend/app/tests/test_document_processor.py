
import pytest

from app.services.rag.document_processor import (
    clean_document,
    split_into_chunks,
    process_release_document,
)


# ============================================================
# DOCUMENT CLEANING TESTS
# ============================================================

def test_clean_document_normalizes_windows_line_endings():
    text = "Version 2.0\r\n\r\nNew API\r\n"

    result = clean_document(text)

    assert result == "Version 2.0\n\nNew API"


def test_clean_document_removes_excessive_blank_lines():
    text = "First section\n\n\n\nSecond section"

    result = clean_document(text)

    assert result == "First section\n\nSecond section"


def test_clean_document_rejects_empty_text():
    with pytest.raises(ValueError, match="cannot be empty"):
        clean_document("   ")


def test_clean_document_rejects_non_string_input():
    with pytest.raises(ValueError, match="must be a string"):
        clean_document(None)


# ============================================================
# CHUNK SPLITTING TESTS
# ============================================================

def test_split_into_chunks_splits_long_document():
    text = "A" * 250

    chunks = split_into_chunks(
        text,
        chunk_size=100,
        overlap=20,
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_split_into_chunks_preserves_all_text_without_overlap():
    text = "First sentence. Second sentence. Third sentence."

    chunks = split_into_chunks(
        text,
        chunk_size=20,
        overlap=0,
    )

    reconstructed = " ".join(chunks)

    for word in text.split():
        assert word in reconstructed


def test_split_into_chunks_creates_overlap():
    text = "A" * 250

    chunks = split_into_chunks(
        text,
        chunk_size=100,
        overlap=20,
    )

    assert len(chunks) > 1

    # At least some text from the previous chunk
    # should appear in the next chunk.
    assert chunks[0][-20:] == chunks[1][:20]


def test_split_into_chunks_rejects_empty_text():
    with pytest.raises(ValueError, match="cannot be empty"):
        split_into_chunks("")


def test_split_into_chunks_rejects_invalid_chunk_size():
    with pytest.raises(ValueError, match="greater than zero"):
        split_into_chunks("Some text", chunk_size=0)


def test_split_into_chunks_rejects_invalid_overlap():
    with pytest.raises(ValueError, match="smaller than chunk size"):
        split_into_chunks(
            "Some text",
            chunk_size=100,
            overlap=100,
        )


# ============================================================
# RELEASE DOCUMENT PROCESSING TESTS
# ============================================================

def test_process_release_document_preserves_metadata():
    chunks = process_release_document(
        "Version 2.0 introduced a new API.",
        package_name="requests",
        version="2.0.0",
        source_url="https://example.com/changelog",
    )

    assert len(chunks) == 1

    chunk = chunks[0]

    assert chunk.content == "Version 2.0 introduced a new API."
    assert chunk.package_name == "requests"
    assert chunk.version == "2.0.0"
    assert chunk.source_url == "https://example.com/changelog"
    assert chunk.chunk_index == 0


def test_process_release_document_creates_sequential_chunk_indexes():
    text = "A" * 250

    chunks = process_release_document(
        text,
        package_name="requests",
        version="2.0.0",
        chunk_size=100,
        overlap=20,
    )

    indexes = [chunk.chunk_index for chunk in chunks]

    assert len(chunks) > 1
    assert indexes == list(range(len(chunks)))


def test_process_release_document_rejects_missing_package_name():
    with pytest.raises(ValueError, match="Package name cannot be empty"):
        process_release_document(
            "Some release notes",
            package_name=" ",
            version="2.0.0",
        )


def test_process_release_document_rejects_missing_version():
    with pytest.raises(ValueError, match="Version cannot be empty"):
        process_release_document(
            "Some release notes",
            package_name="requests",
            version=" ",
        )
