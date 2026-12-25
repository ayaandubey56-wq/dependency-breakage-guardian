
from logging.config import fileConfig

from alembic import context

from app.db import database_url, engine
from app.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Load all SQLAlchemy models through Base metadata.
target_metadata = Base.metadata


def include_object(object, name, type_, reflected, compare_to):
    """
    Prevent Alembic from proposing deletion of existing database
    tables that are not represented in the application's metadata.
    """
    if type_ == "table" and reflected and compare_to is None:
        return False

    return True


def run_migrations_offline() -> None:
    url = database_url.render_as_string(hide_password=False)

    # Escape percent signs for ConfigParser interpolation.
    url = url.replace("%", "%%")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
