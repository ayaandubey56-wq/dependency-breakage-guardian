
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import ManifestDependency, ManifestUpload


def main():
    with SessionLocal() as session:
        upload_count = session.scalar(
            select(func.count()).select_from(ManifestUpload)
        )

        dependency_count = session.scalar(
            select(func.count()).select_from(
                ManifestDependency
            )
        )

    print(f"Manifest uploads: {upload_count}")
    print(f"Manifest dependencies: {dependency_count}")
    print("ORM mappings are working!")


if __name__ == "__main__":
    main()
