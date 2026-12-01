"""Hardening: allergies are marked entered in error instead of deleted, index drift is aligned, audit is append-only.

- B-15: allergies get a status, so removing one keeps it in the chart's history (like vitals).
- B-16: indexes match the models again (``alembic check`` is clean). The composite chart-session index
  and the unique refresh-token index were deliberate and stay; the models now declare them.
- B-20: audit_events rejects UPDATE, DELETE and TRUNCATE at the database level.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "sprint12_07_hardening"
down_revision: Union[str, Sequence[str], None] = "sprint12_06_discipline_charts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("allergies", sa.Column("status", sa.String(20), nullable=False, server_default="recorded"))

    op.create_index("ix_chart_sessions_patient_id", "chart_sessions", ["patient_id"])
    op.create_index("ix_chart_sessions_course_id", "chart_sessions", ["course_id"])
    op.execute("ALTER INDEX ix_medication_administrations_patient RENAME TO ix_medication_administrations_patient_id")
    op.create_index("ix_medication_administrations_medication_id", "medication_administrations", ["medication_id"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION audit_events_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only (% is not allowed)', TG_OP;
        END
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER audit_events_no_change BEFORE UPDATE OR DELETE ON audit_events "
        "FOR EACH ROW EXECUTE FUNCTION audit_events_append_only()"
    )
    op.execute(
        "CREATE TRIGGER audit_events_no_truncate BEFORE TRUNCATE ON audit_events "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_events_append_only()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_events_no_truncate ON audit_events")
    op.execute("DROP TRIGGER IF EXISTS audit_events_no_change ON audit_events")
    op.execute("DROP FUNCTION IF EXISTS audit_events_append_only()")
    op.drop_index("ix_medication_administrations_medication_id", table_name="medication_administrations")
    op.execute("ALTER INDEX ix_medication_administrations_patient_id RENAME TO ix_medication_administrations_patient")
    op.drop_index("ix_chart_sessions_course_id", table_name="chart_sessions")
    op.drop_index("ix_chart_sessions_patient_id", table_name="chart_sessions")
    op.drop_column("allergies", "status")
