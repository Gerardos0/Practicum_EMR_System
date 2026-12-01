"""Appointment status and booking fields; referral status for the receiving discipline."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "sprint12_01_scheduling"
down_revision: Union[str, Sequence[str], None] = "sprint11_03_orders"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("appointments", sa.Column("status", sa.String(length=20), nullable=False, server_default="scheduled"))
    op.add_column("appointments", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("appointments", sa.Column("created_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("appointments", sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True))
    op.create_check_constraint(
        "ck_appointments_status", "appointments", "status IN ('scheduled', 'completed', 'cancelled', 'no_show')"
    )

    op.add_column("referrals", sa.Column("status", sa.String(length=20), nullable=False, server_default="sent"))
    op.add_column("referrals", sa.Column("response_note", sa.Text(), nullable=True))
    op.add_column("referrals", sa.Column("responded_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("referrals", sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_referrals_status", "referrals", "status IN ('sent', 'accepted', 'scheduled', 'completed', 'declined')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_referrals_status", "referrals", type_="check")
    for column in ("responded_at", "responded_by_id", "response_note", "status"):
        op.drop_column("referrals", column)
    op.drop_constraint("ck_appointments_status", "appointments", type_="check")
    for column in ("created_at", "created_by_id", "notes", "status"):
        op.drop_column("appointments", column)
