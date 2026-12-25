
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Project


def main():
    with SessionLocal() as session:
        statement = select(Project).order_by(Project.id)

        projects = session.scalars(statement).all()

        for project in projects:
            print(
                f"ID: {project.id} | "
                f"Name: {project.name} | "
                f"Ecosystem: {project.ecosystem}"
            )

        print(f"Total projects: {len(projects)}")


if __name__ == "__main__":
    main()
