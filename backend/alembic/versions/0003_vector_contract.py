"""Drop legacy embedding blobs and enforce the pgvector contract."""
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("ALTER TABLE chunks DROP COLUMN IF EXISTS embedding")
    op.execute("ALTER TABLE chunks ALTER COLUMN embedding_vector SET NOT NULL")
    op.execute("ALTER TABLE chunks ADD CONSTRAINT chunks_dimensions_384 CHECK (dimensions = 384)")


def downgrade():
    raise RuntimeError("Legacy embedding blobs cannot be restored; recover the pre-0003 PostgreSQL backup")
