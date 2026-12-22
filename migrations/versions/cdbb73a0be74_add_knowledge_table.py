"""add knowledge table

Revision ID: cdbb73a0be74
Revises: dd8e8aa41bed
Create Date: 2026-12-19 12:26:52.366355

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cdbb73a0be74'
down_revision: Union[str, Sequence[str], None] = 'dd8e8aa41bed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.execute("""
    CREATE TABLE knowledge(
        id BIGSERIAL PRIMARY KEY,
        kind TEXT NOT NULL CHECK (kind IN ('schema', 'glossary', 'example')),
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        tsv tsvector GENERATED ALWAYS AS (
            to_tsvector('english', title || ' ' || body)
        ) STORED
    );
    CREATE INDEX knowledge_tsv_idx ON knowledge USING GIN (tsv);
    GRANT SELECT ON knowledge TO app_reader;
    """)


def downgrade():
    op.execute("DROP TABLE knowledge;")