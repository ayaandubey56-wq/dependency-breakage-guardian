
from sqlalchemy import text

from app.db import engine


def main():
    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT current_database(), current_user")
        )

        database_name, database_user = result.one()

    print(f"Connected to database: {database_name}")
    print(f"Connected as user: {database_user}")


if __name__ == "__main__":
    main()
