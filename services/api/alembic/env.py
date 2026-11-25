"""Schema-aware Alembic runner backed by the complete ADORA ORM metadata."""
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

from app.domain.models import Base
from app.core.config import get_settings
from app.infrastructure.database_safety import validate_local_target, attest_disposable

config = context.config
local_url = get_settings().database_url
validate_local_target(local_url)
config.set_main_option("sqlalchemy.url", local_url.replace("%", "%%"))
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
# The SQL-first 0001 revision remains authoritative. Metadata is used only for
# reviewed drift detection and future revisions; application startup never calls create_all().
target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    """Keep autogeneration scoped to the ADORA business schema."""
    if type_ == "schema":
        return name == "adora"
    return True


def run_migrations_offline():
    context.configure(url=config.get_main_option("sqlalchemy.url"),
                      version_table_schema="public",
                      target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"}, include_schemas=True,
                      include_name=include_name, compare_type=True,
                      compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}),
                                     prefix="sqlalchemy.", poolclass=pool.NullPool,
                                     connect_args={"connect_timeout": 3,
                                                   "options": "-c statement_timeout=30000 -c lock_timeout=3000"})
    with connectable.connect() as connection:
        attest_disposable(connection)
        connection.rollback()
        # The local role is also named ``adora``, so PostgreSQL resolves $user as
        # the default schema. Keep Alembic's reflection namespace explicit.
        connection.dialect.default_schema_name = "public"
        context.configure(connection=connection, target_metadata=target_metadata,
                          version_table_schema="public",
                          include_schemas=True, include_name=include_name,
                          compare_type=True, compare_server_default=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
