
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker


# 1. Find the project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 2. Load environment variables from the root .env file
load_dotenv(PROJECT_ROOT / ".env")


# 3. Check that required database settings exist
required_variables = [
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
]

missing_variables = [
    name
    for name in required_variables
    if not os.getenv(name)
]

if missing_variables:
    raise RuntimeError(
        "Missing database environment variables: "
        + ", ".join(missing_variables)
    )


# 4. Build the PostgreSQL connection URL
database_url = URL.create(
    drivername="postgresql+psycopg",
    username=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5432")),
    database=os.environ["POSTGRES_DB"],
)


# 5. Create the SQLAlchemy engine
engine = create_engine(
    database_url,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
)
