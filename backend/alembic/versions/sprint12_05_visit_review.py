"""Rooming review marks on a visit: allergies and medications reviewed, by whom and when."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "sprint12_05_visit_review"
down_revision: Union[str, Sequence[str], None] = "sprint12_04_sim_room_archive"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ("allergies_reviewed_at", sa.DateTime(timezone=True)),
    ("allergies_reviewed_by_name", sa.String(120)),
    ("meds_reviewed_at", sa.DateTime(timezone=True)),
    ("meds_reviewed_by_name", sa.String(120)),
)


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("encounters", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column("encounters", name)
