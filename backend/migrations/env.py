from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from aram_backend.config import get_settings
from aram_backend.database import Base
from aram_backend import models  # noqa: F401

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
# R4: a programmatic caller (desktop init, backup restore) passes the exact
# target URL via config.attributes; otherwise fall back to the ambient settings
# (the CI path, where ARAM_DATABASE_URL is set). No behavior change for CI.
_url = config.attributes.get("database_url") or get_settings().database_url
config.set_main_option("sqlalchemy.url", _url)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
