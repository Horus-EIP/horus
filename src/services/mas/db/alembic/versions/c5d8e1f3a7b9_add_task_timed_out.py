"""flag tasks stopped for exceeding TASK_TIMEOUT

Revision ID: c5d8e1f3a7b9
Revises: b4e2c7a9d1f3
Create Date: 2026-12-11

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5d8e1f3a7b9"
down_revision: Union[str, Sequence[str], None] = "b4e2c7a9d1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("timed_out", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("tasks", "timed_out")
