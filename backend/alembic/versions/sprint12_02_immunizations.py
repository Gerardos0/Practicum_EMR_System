"""Immunization history on the chart (FR-17)."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "sprint12_02_immunizations"
down_revision: Union[str, Sequence[str], None] = "sprint12_01_scheduling"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "immunizations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vaccine", sa.String(length=120), nullable=False),
        sa.Column("administered_on", sa.Date(), nullable=True),
        sa.Column("dose", sa.String(length=60), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by_name", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="recorded"),
    )
    op.create_index("ix_immunizations_patient_id", "immunizations", ["patient_id"])


def downgrade() -> None:
    op.drop_index("ix_immunizations_patient_id", table_name="immunizations")
    op.drop_table("immunizations")
