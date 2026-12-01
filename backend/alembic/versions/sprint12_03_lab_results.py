"""Close the lab order -> result loop: orders can be resulted and results point at their order."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "sprint12_03_lab_results"
down_revision: Union[str, Sequence[str], None] = "sprint12_02_immunizations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_clinical_orders_status", "clinical_orders", type_="check")
    op.create_check_constraint(
        "ck_clinical_orders_status", "clinical_orders", "status IN ('ordered', 'resulted', 'cancelled')"
    )
    op.add_column("clinical_orders", sa.Column("resulted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("clinical_orders", sa.Column("resulted_by_name", sa.String(length=120), nullable=True))
    op.add_column(
        "lab_results",
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("clinical_orders.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_lab_results_order_id", "lab_results", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_lab_results_order_id", table_name="lab_results")
    op.drop_column("lab_results", "order_id")
    op.drop_column("clinical_orders", "resulted_by_name")
    op.drop_column("clinical_orders", "resulted_at")
    op.execute("UPDATE clinical_orders SET status = 'ordered' WHERE status = 'resulted'")
    op.drop_constraint("ck_clinical_orders_status", "clinical_orders", type_="check")
    op.create_check_constraint("ck_clinical_orders_status", "clinical_orders", "status IN ('ordered', 'cancelled')")
