"""Initial PostgreSQL and pgvector schema."""
from pathlib import Path
from alembic import op

revision = "0001"
down_revision = None

def upgrade():
    schema = Path(__file__).resolve().parents[2] / "app" / "core" / "postgres_schema.sql"
    for statement in schema.read_text(encoding="utf-8").split(";"):
        if statement.strip():
            op.execute(statement)

def downgrade():
    for table in ["evaluation_results", "evaluation_runs", "evaluation_cases", "evaluation_datasets", "retrieval_candidates", "retrieval_audits", "request_logs", "feedback", "messages", "conversations", "chunks", "documents", "app_settings"]:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
