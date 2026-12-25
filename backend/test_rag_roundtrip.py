
from app.services.rag.document_processor import process_release_document
from app.services.rag.document_storage import store_documents, search_documents


def main():
    chunks = process_release_document(
        """
        Version 2.0.0

        The deprecated authentication API has been removed.
        Users must migrate to the new authentication interface.
        """,
        package_name="dbg-rag-test",
        version="2.0.0",
        source_url="https://example.com/dbg-rag-test",
    )

    stored = store_documents(chunks)
    print("Documents stored:", stored)

    results = search_documents(
        "Which authentication API was removed?",
        package_name="dbg-rag-test",
        top_k=3,
    )

    print("\nSearch results:")

    for result in results:
        print("Package:", result["package_name"])
        print("Version:", result["version"])
        print("Content:", result["content"])
        print("Similarity:", result["similarity"])


if __name__ == "__main__":
    main()
