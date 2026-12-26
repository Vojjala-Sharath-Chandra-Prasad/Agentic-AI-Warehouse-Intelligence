from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from app.database import models  # noqa: F401 - register tables on Base.metadata
from app.database.base import Base
from app.database.profiles import MigrationDatabase

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        dialect_name="mysql",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    profile = MigrationDatabase()
    engine = create_engine(profile.url(), hide_parameters=True, poolclass=NullPool)
    with engine.connect() as connection:
        identity, database, role = connection.exec_driver_sql(
            "SELECT CURRENT_USER(), DATABASE(), CURRENT_ROLE()"
        ).one()
        if (
            identity.split("@", 1)[0] != profile.user
            or database != profile.name
            or role != "NONE"
        ):
            raise RuntimeError("Unexpected MySQL migration identity or database.")

        # A revision-only grant hides application tables from reflection.
        # Never report them as missing or autogenerate a replacement schema.
        opts = config.cmd_opts
        cmd = getattr(opts, "cmd", None)
        comparing = getattr(opts, "autogenerate", False) or (
            cmd and cmd[0].__name__ == "check"
        )
        if comparing and not set(target_metadata.tables).issubset(
            inspect(connection).get_table_names()
        ):
            raise RuntimeError("Schema comparison requires reviewed metadata access.")
        connection.rollback()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
