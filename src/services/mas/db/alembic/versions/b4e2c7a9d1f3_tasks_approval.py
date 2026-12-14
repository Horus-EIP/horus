"""Record who approved a finished task's answer, and when (issue #142)."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4e2c7a9d1f3"
down_revision: Union[str, Sequence[str], None] = "a13c9e4b6d02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("approved_by", sa.String(), nullable=True))
    op.add_column("tasks", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("tasks", "approved_at")
    op.drop_column("tasks", "approved_by")
