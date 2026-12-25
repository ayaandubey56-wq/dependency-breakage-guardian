
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Project


def main():
    with SessionLocal() as session:
        statement = select(Project).order_by(Project.id)
        projects = session.scalars(statement).all()

        for project in projects:
            print(f"\nProject: {project.name} (ID: {project.id})")

            for analysis in project.analyses:
                print(
                    f"  Dependency: {analysis.dependency_name} | "
                    f"{analysis.current_version} -> "
                    f"{analysis.target_version} | "
                    f"Status: {analysis.status}"
                )


if __name__ == "__main__":
    main()
