"""restrict national_id from app_reader

Revision ID: 16551016512e
Revises: cdbb73a0be74
Create Date: 2026-12-24 15:13:54.342577

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '16551016512e'
down_revision: Union[str, Sequence[str], None] = 'cdbb73a0be74'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("REVOKE SELECT ON customers FROM app_reader;")
    op.execute(
        "GRANT SELECT (id, name, date_of_birth, status, advisor_id, email, phone) "
        "ON customers TO app_reader;"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE SELECT (id, name, date_of_birth, status, advisor_id, email, phone) "
        "ON customers FROM app_reader;"
    )
    op.execute("GRANT SELECT ON customers TO app_reader;")