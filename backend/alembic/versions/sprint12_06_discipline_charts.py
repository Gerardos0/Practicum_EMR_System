"""Discipline charts: PHYT courses become physical therapy, a rehab flowsheet, and medication reconciliation.

- Courses get a physical_therapy track; PHYT courses move to it, and their students enrolled as nursing
  move to physical therapy (PHYT 6310 is a PT course, graded with a PT daily-note rubric).
- therapy_records holds the PT flowsheet: tests and measures, goals, treatment given, and the plan of care.
- Medications record what the patient reports actually taking (pharmacy medication history).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "sprint12_06_discipline_charts"
down_revision: Union[str, Sequence[str], None] = "sprint12_05_visit_review"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MED_COLUMNS = (
    ("reconcile_status", sa.String(30)),
    ("reconcile_note", sa.Text()),
    ("reconciled_at", sa.DateTime(timezone=True)),
    ("reconciled_by_name", sa.String(120)),
)


def upgrade() -> None:
    op.drop_constraint("ck_courses_track", "courses", type_="check")
    op.create_check_constraint(
        "ck_courses_track", "courses", "track IS NULL OR track IN ('pharmacy', 'nursing', 'physical_therapy')"
    )
    op.execute("UPDATE courses SET track = 'physical_therapy' WHERE upper(code) LIKE 'PHYT%'")
    op.execute(
        """
        UPDATE course_memberships m
           SET discipline_id = pt.id
          FROM courses c, disciplines pt, disciplines nu
         WHERE m.course_id = c.id
           AND upper(c.code) LIKE 'PHYT%'
           AND pt.code = 'physical_therapy'
           AND nu.code = 'nursing'
           AND m.discipline_id = nu.id
        """
    )

    op.create_table(
        "therapy_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("category", sa.String(40), nullable=True),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("side", sa.String(12), nullable=True),
        sa.Column("value", sa.String(120), nullable=True),
        sa.Column("unit", sa.String(40), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded_by_name", sa.String(120), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="recorded"),
        sa.CheckConstraint("kind IN ('measure', 'goal', 'treatment', 'plan')", name="ck_therapy_records_kind"),
    )
    op.create_index("ix_therapy_records_patient_id", "therapy_records", ["patient_id"])
    op.create_index("ix_therapy_records_encounter_id", "therapy_records", ["encounter_id"])

    for name, kind in MED_COLUMNS:
        op.add_column("medications", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(MED_COLUMNS):
        op.drop_column("medications", name)
    op.drop_index("ix_therapy_records_encounter_id", table_name="therapy_records")
    op.drop_index("ix_therapy_records_patient_id", table_name="therapy_records")
    op.drop_table("therapy_records")
    # PHYT courses fall back to having no stored track; enrollment disciplines are left as they are.
    op.execute("UPDATE courses SET track = NULL WHERE track = 'physical_therapy'")
    op.drop_constraint("ck_courses_track", "courses", type_="check")
    op.create_check_constraint("ck_courses_track", "courses", "track IS NULL OR track IN ('pharmacy', 'nursing')")
