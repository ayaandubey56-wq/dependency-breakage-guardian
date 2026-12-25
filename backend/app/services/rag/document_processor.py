
import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass
class DocumentChunk:
    """A processed section of a release note or changelog."""

    content: str
    package_name: str
    version: str
    source_url: str | None
    chunk_index: int


def clean_document(text: str) -> str:
    """Clean release-note text while preserving meaningful information."""

    if not isinstance(text, str):
        raise ValueError("Document text must be a string.")

    if not text.strip():
        raise ValueError("Document text cannot be empty.")

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(lines)

    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def split_into_chunks(
    text: str,
    *,
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[str]:
    """Split document text using LangChain's recursive text splitter."""

    if not isinstance(text, str):
        raise ValueError("Text must be a string.")

    if not text.strip():
        raise ValueError("Text cannot be empty.")

    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool):
        raise ValueError("Chunk size must be an integer.")

    if not isinstance(overlap, int) or isinstance(overlap, bool):
        raise ValueError("Overlap must be an integer.")

    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "Overlap must be non-negative and smaller than chunk size."
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
    )

    return splitter.split_text(text)


def process_release_document(
    text: str,
    *,
    package_name: str,
    version: str,
    source_url: str | None = None,
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[DocumentChunk]:
    """Clean and split release notes into metadata-rich chunks."""

    if not isinstance(package_name, str) or not package_name.strip():
        raise ValueError("Package name cannot be empty.")

    if not isinstance(version, str) or not version.strip():
        raise ValueError("Version cannot be empty.")

    if source_url is not None and not isinstance(source_url, str):
        raise ValueError("Source URL must be a string or None.")

    cleaned_text = clean_document(text)

    text_chunks = split_into_chunks(
        cleaned_text,
        chunk_size=chunk_size,
        overlap=overlap,
    )

    return [
        DocumentChunk(
            content=chunk,
            package_name=package_name.strip(),
            version=version.strip(),
            source_url=source_url,
            chunk_index=index,
        )
        for index, chunk in enumerate(text_chunks)
    ]
