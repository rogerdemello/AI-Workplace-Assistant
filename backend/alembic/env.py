from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

# Import models to register them with Base.metadata
from app.database import Base
from app.config import settings, live_setting
import app.models

target_metadata = Base.metadata

# Get alembic config
config = context.config

# Configure logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Resolve the database URL the same way the app does so `alembic` and the
# running service always target the same database. Precedence:
#   1. an explicit DATABASE_URL in the shell environment (CI / one-off overrides)
#   2. app settings, which load the project-root .env (the app's real DB)
#   3. the alembic.ini placeholder (last resort)
url = live_setting("DATABASE_URL") or config.get_main_option("sqlalchemy.url")
config.set_main_option("sqlalchemy.url", url)


def _is_fresh_database(connection) -> bool:
    """True when the database has no tables at all (not even alembic_version)."""
    from sqlalchemy import inspect

    return not inspect(connection).get_table_names()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        from alembic.script import ScriptDirectory

        head_rev = ScriptDirectory.from_config(config).get_current_head()
        if _is_fresh_database(connection) and context.get_revision_argument() == head_rev:
            # The historical chain cannot build the schema from nothing (its root
            # revision alters a table it never creates). For an empty database,
            # build the complete current schema from the models and stamp head,
            # so `alembic upgrade head` works on a fresh deploy and every future
            # revision applies normally on top.
            Base.metadata.create_all(bind=connection)
            script = ScriptDirectory.from_config(config)
            with context.begin_transaction():
                context.get_context().stamp(script, "head")
            connection.commit()
            return

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
