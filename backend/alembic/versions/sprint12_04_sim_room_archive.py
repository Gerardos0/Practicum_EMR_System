"""Sim Center rooms can be archived (kept for history, hidden from check-in)."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "sprint12_04_sim_room_archive"
down_revision: Union[str, Sequence[str], None] = "sprint12_03_lab_results"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sim_lab_rooms", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("sim_lab_rooms", "archived_at")
