"""The seeded demo keeps the clinic flow for simulation patients only."""
import pytest
from sqlalchemy import func, select

from app.models.clinical import ClinicalNote, Patient, SimLabRoom, SimulationAssignment
from app.models.user import Permission, User

PRE_VISIT = {"Scheduled", "Checked in", "Roomed", "Waiting"}


@pytest.mark.asyncio
async def test_homework_charts_never_sit_in_the_clinic_flow(db_session):
    rows = (await db_session.execute(
        select(Patient.mrn, Patient.encounter_status).where(Patient.mode.in_(["assessment", "practice"]))
    )).all()
    assert rows
    assert [mrn for mrn, status in rows if status in PRE_VISIT] == []


@pytest.mark.asyncio
async def test_seed_has_simulation_patients_in_each_clinic_stage(db_session):
    sims = (await db_session.scalars(
        select(Patient).where(Patient.mode == "simulation", Patient.mrn.like("SIM-%"))
    )).all()
    by_mrn = {row.mrn: row for row in sims}
    assert by_mrn["SIM-1001"].encounter_status == "Checked in"
    assert by_mrn["SIM-1002"].encounter_status == "Roomed"
    assert by_mrn["SIM-1003"].encounter_status == "Scheduled"
    for row in by_mrn.values():
        # SIM-1005 is the finished visit waiting for instructor review.
        assert row.simulation_phase == ("ready" if row.mrn == "SIM-1005" else "waiting_vitals")
        station = await db_session.scalar(
            select(SimulationAssignment.station).where(SimulationAssignment.patient_id == row.id)
        )
        assert station == "nurse"


@pytest.mark.asyncio
async def test_seed_has_a_simulation_note_waiting_for_review(db_session):
    chart = await db_session.scalar(select(Patient).where(Patient.mrn == "SIM-1005"))
    assert chart is not None and chart.mode == "simulation"
    notes = (await db_session.scalars(select(ClinicalNote).where(ClinicalNote.patient_id == chart.id))).all()
    assert [(n.status, n.kind, n.mode) for n in notes] == [("pending_review", "visit", "simulation")]


@pytest.mark.asyncio
async def test_seed_uses_realistic_names(db_session):
    names = (await db_session.execute(select(Patient.first_name, Patient.last_name, Patient.practice_label))).all()
    text = " ".join(f"{first} {last} {label or ''}" for first, last, label in names).lower()
    for junk in ("einstein", "stark", "maximoff", "test patient", "kamar-taj"):
        assert junk not in text
    emails = (await db_session.scalars(select(User.email))).all()
    assert not any("parker" in email or "murdock" in email for email in emails)


@pytest.mark.asyncio
async def test_reset_clears_people_and_charts_but_keeps_reference_data(db_session):
    from app.scripts.seed import reset_counts, reset_demo_data

    counts = await reset_counts(db_session)
    assert counts["patients"] > 0 and counts["users"] > 0
    assert "sim_lab_rooms" not in counts and "permissions" not in counts

    await reset_demo_data(db_session)

    assert await db_session.scalar(select(func.count()).select_from(Patient)) == 0
    assert await db_session.scalar(select(func.count()).select_from(User)) == 0
    assert await db_session.scalar(select(func.count()).select_from(SimLabRoom)) > 0
    assert await db_session.scalar(select(func.count()).select_from(Permission)) > 0


@pytest.mark.asyncio
async def test_clarissa_has_two_graded_assignments(db_session):
    from app.models.clinical import ClinicalNote

    clarissa = await db_session.scalar(select(User).where(User.email == "clarissa.dominguez@miners.utep.edu"))
    charts = (await db_session.scalars(
        select(Patient).where(
            Patient.owner_id == clarissa.id, Patient.deleted_at.is_(None), Patient.mrn.in_(["TR-10030-CD", "TR-10112-CD"]),
        )
    )).all()
    assert sorted(row.mrn for row in charts) == ["TR-10030-CD", "TR-10112-CD"]
    for chart in charts:
        notes = (await db_session.scalars(
            select(ClinicalNote).where(
                ClinicalNote.patient_id == chart.id,
                ClinicalNote.author_id == clarissa.id,
                ClinicalNote.archived.is_(False),
            )
        )).all()
        assert [note.status for note in notes] == ["cosigned"]
        assert len(notes[0].rubric_scores["criteria"]) == 5
        assert notes[0].rubric_scores["overall_feedback"]
        assert chart.encounter_status == "Checked out"


@pytest.mark.asyncio
async def test_demo_keeps_a_short_list_of_practice_charts(db_session):
    from app.models.clinical import Course

    rows = (await db_session.execute(
        select(Course.code, Patient.mrn)
        .join(Course, Course.id == Patient.course_id)
        .where(Patient.mode == "practice", Patient.deleted_at.is_(None))
    )).all()
    by_course: dict[str, set[str]] = {}
    for code, mrn in rows:
        by_course.setdefault(code, set()).add(mrn)
    assert by_course["PHAR 5320"] == {"TR-20001", "TR-20003", "TR-20004", "TR-20005"}
    assert by_course["PHYT 6310"] == {"TR-20002", "TR-20021"}


@pytest.mark.asyncio
async def test_review_queue_has_no_one_line_filler(db_session):
    from app.models.clinical import ClinicalNote

    rows = (await db_session.execute(
        select(Patient.mrn, ClinicalNote.content)
        .join(Patient, Patient.id == ClinicalNote.patient_id)
        .where(
            Patient.deleted_at.is_(None),
            ClinicalNote.archived.is_(False),
            ClinicalNote.status.in_(["pending_review", "returned", "cosigned"]),
        )
    )).all()
    assert rows
    filler = {"Follow-up from last week.", "Student plan is too thin.", "Pain with the activity that brought them in.", "Still limited."}
    assert [mrn for mrn, content in rows if set((content or {}).values()) & filler] == []


@pytest.mark.asyncio
async def test_startup_renames_placeholder_records_from_older_seeds(db_session):
    from app.scripts.seed import _legacy_cleanup

    student = await db_session.scalar(select(User).where(User.email == "mateo.flores@miners.utep.edu"))
    student.email, student.first_name, student.last_name = "peter.parker@miners.utep.edu", "Peter", "Parker"
    chart = await db_session.scalar(select(Patient).where(Patient.mrn == "TR-10057-DR"))
    chart.first_name, chart.last_name = "Albert", "Einstein"
    rosa = await db_session.scalar(select(Patient).where(Patient.mrn == "TR-20001"))
    rosa.practice_label, rosa.encounter_status = "Test Patient A", "Checked in"
    await db_session.flush()

    await _legacy_cleanup(db_session)

    assert (student.email, student.first_name, student.last_name) == ("mateo.flores@miners.utep.edu", "Mateo", "Flores")
    assert (chart.first_name, chart.last_name) == ("Arturo", "Escobedo")
    assert rosa.practice_label == "Practice: Hypertension"
    assert rosa.encounter_status == "In progress"


@pytest.mark.asyncio
async def test_demo_shows_one_pharmacy_practice_case_with_a_dose_flag(db_session):
    from app.models.clinical import Course
    from app.scripts.seed import _demo_practice

    await _demo_practice(db_session)
    await _demo_practice(db_session)  # startup runs it on every deploy
    practice = set((await db_session.scalars(
        select(Patient.mrn).join(Course, Course.id == Patient.course_id)
        .where(Course.code == "PHAR 5320", Patient.mode == "practice", Patient.deleted_at.is_(None))
    )).all())
    assert practice == {"TR-20001"}
    rosa = await db_session.scalar(select(Patient).where(Patient.mrn == "TR-20001"))
    await db_session.refresh(rosa, attribute_names=["medications"])
    flagged = [med for med in rosa.medications if med.flags]
    assert [med.name for med in flagged] == ["Potassium chloride ER"]
    assert flagged[0].flags[0]["code"] == "missing_unit"


@pytest.mark.asyncio
async def test_clarissa_has_a_fresh_gloria_ramos_case_for_the_pharmacy_demo(db_session):
    from app.models.clinical import ClinicalNote

    clarissa = await db_session.scalar(select(User).where(User.email == "clarissa.dominguez@miners.utep.edu"))
    charts = (await db_session.scalars(
        select(Patient).where(Patient.owner_id == clarissa.id, Patient.deleted_at.is_(None))
    )).all()
    gloria = [row for row in charts if row.last_name == "Ramos"]
    assert len(gloria) == 1
    assert gloria[0].mode == "assessment"
    assert gloria[0].encounter_status == "In progress"
    notes = await db_session.scalar(select(func.count()).select_from(ClinicalNote).where(ClinicalNote.patient_id == gloria[0].id))
    assert notes == 0
    pharmacy = [row for row in charts if row.course_id == gloria[0].course_id]
    assert len(pharmacy) == 4  # two graded assignments, this one, and Jorge Medina
    medina = [row for row in pharmacy if row.mrn == "TR-10071-CD"]
    assert len(medina) == 1 and medina[0].encounter_status == "In progress"


@pytest.mark.asyncio
async def test_startup_never_adds_a_second_gloria_copy(db_session):
    from app.models.clinical import Course
    from app.scripts.seed import _ensure_fresh_pharmacy_visit

    clarissa = await db_session.scalar(select(User).where(User.email == "clarissa.dominguez@miners.utep.edu"))
    gerardo = await db_session.scalar(select(User).where(User.email == "gerardo.sillas@utep.edu"))
    phar = await db_session.scalar(select(Course).where(Course.code == "PHAR 5320").order_by(Course.term.desc()))
    mine = select(Patient.id).where(Patient.owner_id == clarissa.id, Patient.last_name == "Ramos", Patient.deleted_at.is_(None))
    before = (await db_session.scalars(mine)).all()
    await _ensure_fresh_pharmacy_visit(db_session, phar, gerardo)
    await db_session.flush()
    assert (await db_session.scalars(mine)).all() == before


@pytest.mark.asyncio
async def test_clarissa_has_two_graded_pt_assignments(db_session):
    from app.models.clinical import ClinicalNote, Course, CourseMembership

    clarissa = await db_session.scalar(select(User).where(User.email == "clarissa.dominguez@miners.utep.edu"))
    pt = await db_session.scalar(select(Course).where(Course.code == "PHYT 6310"))
    seat = await db_session.scalar(select(CourseMembership).where(
        CourseMembership.user_id == clarissa.id, CourseMembership.course_id == pt.id,
    ))
    assert seat is not None and seat.deactivated_at is None
    charts = (await db_session.scalars(
        select(Patient).where(Patient.owner_id == clarissa.id, Patient.course_id == pt.id, Patient.deleted_at.is_(None))
    )).all()
    assert sorted(row.mrn for row in charts) == ["TR-63001-CD", "TR-63002-CD"]
    totals = []
    for chart in charts:
        notes = (await db_session.scalars(select(ClinicalNote).where(
            ClinicalNote.patient_id == chart.id, ClinicalNote.archived.is_(False),
        ))).all()
        assert [note.status for note in notes] == ["cosigned"]
        totals.append(sum(item["score"] for item in notes[0].rubric_scores["criteria"]))
        assert chart.encounter_status == "Checked out"
    assert sorted(totals) == [86, 93]


@pytest.mark.asyncio
async def test_clarissa_has_an_open_simulation_as_the_nurse(db_session):
    clarissa = await db_session.scalar(select(User).where(User.email == "clarissa.dominguez@miners.utep.edu"))
    sim = await db_session.scalar(select(Patient).where(Patient.mrn == "SIM-1004"))
    assert sim is not None and sim.mode == "simulation" and sim.encounter_status == "Scheduled"
    seat = await db_session.scalar(select(SimulationAssignment).where(
        SimulationAssignment.patient_id == sim.id, SimulationAssignment.user_id == clarissa.id,
    ))
    assert seat is not None
