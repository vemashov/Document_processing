from logging.config import fileConfig
import os
from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config
url = config.attributes.get("database_url") or os.getenv("KA_DATABASE_URL") or config.get_main_option("sqlalchemy.url")
if not url:
    raise RuntimeError("KA_DATABASE_URL is required for Alembic migrations")
if not url.startswith(("postgresql://", "postgresql+psycopg://")):
    raise RuntimeError("KA_DATABASE_URL must use a PostgreSQL connection URL")
config.set_main_option("sqlalchemy.url", url)
if config.config_file_name and config.get_section("loggers"):
    fileConfig(config.config_file_name)
target_metadata = None

def run_migrations_offline():
    context.configure(url=config.get_main_option("sqlalchemy.url"), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    section = config.get_section(config.config_ini_section, {})
    engine = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    schema = config.attributes.get("schema")
    with engine.connect() as connection:
        if schema:
            connection.exec_driver_sql(f'SET search_path TO "{schema}", public')
            connection.commit()
        context.configure(connection=connection, version_table_schema=schema)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
