"""Add per-user personal agent settings."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a6b2d8e4f901"
down_revision: Union[str, Sequence[str], None] = "c5d8e1f3a7b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_settings",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("allowed_sources", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("schedule_time", sa.Time(), server_default=sa.text("'09:00:00'"), nullable=False),
        sa.Column("timezone", sa.String(64), server_default=sa.text("'UTC'"), nullable=False),
        sa.Column("quiet_hours", sa.JSON(), nullable=True),
        sa.Column(
            "tone",
            sa.Enum("short", "detailed", name="tone_enum", native_enum=False, length=32),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.execute("INSERT INTO agent_settings (user_id, tone) SELECT id, 'detailed' FROM users")


def downgrade() -> None:
    op.drop_table("agent_settings")
