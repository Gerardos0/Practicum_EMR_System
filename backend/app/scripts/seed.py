"""Demo courses, users, and charts."""
import argparse
import asyncio
import getpass
import os
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select, text, update
from sqlalchemy.orm import selectinload

import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import AsyncSessionLocal, engine
from app.models.audit import AuditEvent
from app.models.clinical import (
    CHART_COLLECTIONS,
    Allergy,
    Appointment,
    CaseAnswerKey,
    ClinicalNote,
    Course,
    CourseMembership,
    Encounter,
    LabResult,
    Medication,
    NoteAddendum,
    NoteComment,
    Patient,
    Problem,
    Referral,
    LungSound,
    Vital,
    make_encounter,
)
from app.models.user import Discipline, Permission, Role, User
from app.services.access import ROLE_PERMISSIONS
from app.services.charts import chart_snapshot

NS = uuid.UUID("8f3c1a2e-6b4d-4e7a-9c11-2d5e6f708192")


def sid(key: str) -> uuid.UUID:
    return uuid.uuid5(NS, key)


DISCIPLINES = {
    "pharmacy": "Pharmacy",
    "physical_therapy": "Physical Therapy",
    "occupational_therapy": "Occupational Therapy",
    "speech_language_pathology": "Speech-Language Pathology",
    "nursing": "Nursing",
}

PERMISSIONS = {
    "patient:create": "Create a patient chart",
    "patient:update_status": "Change lifecycle, encounter, or care-setting status",
    "patient:reset_practice": "Restore a practice chart to its starting state",
    "encounter:advance": "Advance the encounter status during a visit",
    "note:author": "Write and sign a clinical note",
    "note:cosign": "Co-sign or return a student note",
    "note:view_sensitive": "Open a note created from a sensitive template",
    "referral:create": "Write a referral",
    "roster:import": "Import or remove students on a course roster",
    "instructor:remove": "Remove an instructor from a course",
    "course:create": "Create courses",
    "course:manage_status": "Start, end, or archive courses",
    "course:manage_access": "Manage course membership access",
    "user:manage_access": "Deactivate or reactivate user accounts",
    "report:run": "Run course reports",
    "audit:view": "Review the audit trail",
    "case:author": "Create and edit case masters",
    "instructor:manage": "Add or remove instructors on a course",
    "report:export_teaching": "Export grade bands and chart time",
    "portal:view": "View the patient portal",
    "portal:edit": "Edit patient portal information",
}


def _demo_password() -> str | None:
    if os.environ.get("SEED_DEMO_PASSWORD"):
        return os.environ["SEED_DEMO_PASSWORD"]
    if settings.ENVIRONMENT == "production":
        return None
    return "practicum-demo"


async def seed(admin_email: str | None, admin_password: str | None) -> None:
    async with AsyncSessionLocal() as db:
        permissions = await _upsert_permissions(db)
        disciplines = await _upsert_disciplines(db)
        roles = await _upsert_roles(db, permissions)
        await _drop_obsolete(db)
        await _legacy_cleanup(db)
        await _seed_courses_and_people(db, roles, disciplines, _demo_password())
        await _repair_demo(db)
        if admin_email and admin_password:
            await _ensure_admin(db, roles["admin"], admin_email, admin_password)
        await db.commit()
    print(f"Seeded {len(PERMISSIONS)} permissions, {len(DISCIPLINES)} disciplines, {len(ROLE_PERMISSIONS)} roles.")


async def _upsert_permissions(db) -> dict[str, Permission]:
    existing = {row.code: row for row in (await db.scalars(select(Permission))).all()}
    for code, description in PERMISSIONS.items():
        if code not in existing:
            row = Permission(code=code, description=description)
            db.add(row)
            existing[code] = row
    await db.flush()
    return existing


async def _upsert_disciplines(db) -> dict[str, Discipline]:
    existing = {row.code: row for row in (await db.scalars(select(Discipline))).all()}
    for code, name in DISCIPLINES.items():
        if code not in existing:
            row = Discipline(code=code, name=name)
            db.add(row)
            existing[code] = row
    await db.flush()
    return existing


async def _upsert_roles(db, permissions: dict[str, Permission]) -> dict[str, Role]:
    existing = {
        row.code: row
        for row in (await db.scalars(select(Role).options(selectinload(Role.permissions)))).all()
    }
    names = {
        "student": "Student",
        "instructor": "Instructor",
        "admin": "Administrator",
        "course_coordinator": "Course Coordinator",
        "front_desk": "Front Desk",
        "patient": "Patient",
    }
    for code, perm_codes in ROLE_PERMISSIONS.items():
        role = existing.get(code)
        if role is None:
            role = Role(code=code, name=names[code])
            db.add(role)
            existing[code] = role
            await db.flush()
        await db.refresh(role, attribute_names=["permissions"])
        role.permissions = [permissions[item] for item in perm_codes]
    await db.flush()
    return existing


async def _drop_obsolete(db) -> None:
    for role in (await db.scalars(select(Role))).all():
        if role.code not in ROLE_PERMISSIONS:
            await db.delete(role)
    for perm in (await db.scalars(select(Permission))).all():
        if perm.code not in PERMISSIONS:
            await db.delete(perm)
    all_disciplines = (await db.scalars(select(Discipline))).all()
    stale = [row.id for row in all_disciplines if row.code not in DISCIPLINES]
    if stale:
        await db.execute(update(User).where(User.discipline_id.in_(stale)).values(discipline_id=None))
        for row in all_disciplines:
            if row.code not in DISCIPLINES:
                await db.delete(row)
    await db.flush()


async def _seed_courses_and_people(db, roles, disciplines, password: str | None) -> None:
    if password is None:
        return
    phar = await _course(db, "PHAR 5320", "Pharmacotherapy Skills Lab", "Fall 2026", "SOAP-note-rubric.pdf")
    pt = await _course(db, "PHYT 6310", "Clinical Practice I", "Fall 2026", "PT-daily-note-rubric.pdf")
    intro = await _course(
        db, "PHAR 5101", "Intro to Pharmacy", "Fall 2026", "SOAP-note-rubric.pdf", guardrail_profile="intro_pharmacy",
    )
    hashed = hash_password(password)
    daniel = await _person(db, "daniel.reyes@miners.utep.edu", "Daniel", "Reyes", "800123456", "4412", hashed)
    clarissa = await _person(db, "clarissa.dominguez@miners.utep.edu", "Clarissa", "Dominguez", "800654321", "9087", hashed)
    gerardo = await _person(db, "gerardo.sillas@utep.edu", "Gerardo", "Sillas", None, "2260", hashed)
    joe = await _person(db, "joe.mota@utep.edu", "Joe", "Mota", None, "5521", hashed)
    ana = await _person(db, "ana.rios@miners.utep.edu", "Ana", "Rios", "800111111", None, hashed)
    sam = await _person(db, "sam.torres@miners.utep.edu", "Sam", "Torres", "800222222", None, hashed)
    luis = await _person(db, "luis.ortega@miners.utep.edu", "Luis", "Ortega", "800333333", None, hashed)
    if roles["admin"] not in gerardo.roles:
        gerardo.roles.append(roles["admin"])
    program_admin = await _person(db, "clarissa.dominguez@utep.edu", "Clarissa", "Dominguez", None, None, hashed)
    if roles["admin"] not in program_admin.roles:
        program_admin.roles.append(roles["admin"])
    pharmacy = disciplines["pharmacy"]
    therapy = disciplines["physical_therapy"]
    await _member(db, daniel, phar, roles["student"], pharmacy)
    await _member(db, clarissa, phar, roles["student"], pharmacy)
    await _member(db, ana, phar, roles["student"], pharmacy)
    await _member(db, sam, phar, roles["student"], pharmacy)
    await _member(db, luis, pt, roles["student"], therapy)
    await _member(db, gerardo, phar, roles["instructor"], None)
    await _member(db, gerardo, pt, roles["instructor"], None)
    await _member(db, joe, phar, roles["instructor"], None)
    await _member(db, daniel, intro, roles["student"], pharmacy)
    await _member(db, gerardo, intro, roles["instructor"], None)
    await _member(db, joe, intro, roles["instructor"], None)
    await _charts(db, phar, pt, ana, sam, luis, gerardo, daniel, clarissa)
    rosa = await db.scalar(select(Patient).where(Patient.mrn == "TR-20001"))
    await _ensure_patient_portal_user(db, roles["patient"], rosa, hashed)
    await _more_demo(db, phar, daniel, clarissa, ana, gerardo, pharmacy, therapy)
    await _mixed_names(db, phar, pt, daniel, luis, gerardo, joe, pharmacy, therapy, hashed)
    await _simulations(db, gerardo)
    await _clarissa_pt_charts(db)
    await _clarissa_open_case(db)
    await _clarissa_work(db, gerardo)
    await _ensure_fresh_pharmacy_visit(db, phar, gerardo)
    await _retire_clutter(db)


async def _course(db, code: str, title: str, term: str, rubric: str, *, guardrail_profile: str = "practicum") -> Course:
    from app.services.course_track import track_for_code

    course = await db.scalar(select(Course).where(Course.code == code, Course.term == term))
    track = track_for_code(code)
    if course is None:
        course = Course(
            code=code, title=title, term=term, rubric_file_name=rubric, guardrail_profile=guardrail_profile,
            grading_guide=_guide_for(rubric), track=track,
        )
        db.add(course)
        await db.flush()
    else:
        if course.grading_guide is None:
            course.grading_guide = _guide_for(rubric)
        if course.track != track:
            course.track = track
    return course


async def _person(db, email, first, last, university_id, phone, hashed) -> User:
    user = await db.scalar(select(User).options(selectinload(User.roles)).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            first_name=first,
            last_name=last,
            university_id=university_id,
            phone_last4=phone,
            hashed_password=hashed,
            must_change_password=False,
            is_active=True,
        )
        db.add(user)
        await db.flush()
    await db.refresh(user, attribute_names=["roles"])
    return user


async def _ensure_patient_portal_user(db, patient_role: Role, patient: Patient, hashed_password: str) -> User:
    email = "patient.demo@example.com"
    user = await db.scalar(select(User).options(selectinload(User.roles)).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            first_name="Rosa",
            last_name="Demo",
            hashed_password=hashed_password,
            must_change_password=False,
            is_active=True,
            portal_patient_id=patient.id,
            roles=[patient_role],
        )
        db.add(user)
    else:
        user.first_name = "Rosa"
        user.last_name = "Demo"
        user.hashed_password = hashed_password
        user.must_change_password = False
        user.is_active = True
        user.archived_at = None
        user.purged_at = None
        user.deleted_at = None
        user.portal_patient_id = patient.id
        if patient_role not in user.roles:
            user.roles.append(patient_role)
    await db.flush()
    return user


async def _member(db, user: User, course: Course, role: Role, discipline: Discipline | None) -> None:
    found = await db.scalar(
        select(CourseMembership).where(
            CourseMembership.user_id == user.id,
            CourseMembership.course_id == course.id,
            CourseMembership.role_id == role.id,
        )
    )
    if found is None:
        db.add(
            CourseMembership(
                user_id=user.id,
                course_id=course.id,
                role_id=role.id,
                discipline_id=discipline.id if discipline else None,
            )
        )
    elif discipline is not None and found.discipline_id != discipline.id:
        found.discipline_id = discipline.id


async def _ensure_admin(db, admin_role: Role, email: str, password: str) -> None:
    user = await db.scalar(select(User).options(selectinload(User.roles)).where(User.email == email.strip().lower()))
    if user:
        print(f"Admin {email} already exists -- skipped.")
        return
    db.add(
        User(
            email=email.strip().lower(),
            first_name="Admin",
            last_name="User",
            hashed_password=hash_password(password),
            must_change_password=False,
            roles=[admin_role],
        )
    )


async def _charts(
    db, phar: Course, pt: Course, ana: User, sam: User, luis: User, gerardo: User, daniel: User, clarissa: User,
) -> None:
    pharmacy = await db.scalar(select(Discipline).where(Discipline.code == "pharmacy"))
    therapy = await db.scalar(select(Discipline).where(Discipline.code == "physical_therapy"))
    nursing = await db.scalar(select(Discipline).where(Discipline.code == "nursing"))

    rosa = await _ensure_chart(db, "TR-20001", lambda: _rosa(phar))
    elena = await _ensure_chart(db, "TR-20003", lambda: _elena(phar))
    marcus = await _ensure_chart(db, "TR-20002", lambda: _marcus(pt))
    hector = await _ensure_chart(db, "TR-20004", lambda: _hector(phar))
    priya = await _ensure_chart(db, "TR-20005", lambda: _priya(phar))
    omar = await _ensure_chart(db, "TR-20006", lambda: _omar(phar))
    keisha = await _ensure_chart(db, "TR-20007", lambda: _keisha(phar))
    tomas = await _ensure_chart(db, "TR-20008", lambda: _tomas(phar))
    nadine = await _ensure_chart(db, "TR-20009", lambda: _nadine(phar))
    sofia = await _ensure_chart(db, "TR-20021", lambda: _sofia(pt))
    deshawn = await _ensure_chart(db, "TR-20022", lambda: _deshawn(pt))
    escobedo_ana = await _ensure_chart(db, "TR-10057-AR", lambda: _t2dm(phar, ana, "TR-10057-AR"))
    escobedo_sam = await _ensure_chart(db, "TR-10057-ST", lambda: _t2dm(phar, sam, "TR-10057-ST"))
    escobedo_daniel = await _ensure_chart(db, "TR-10057-DR", lambda: _t2dm(phar, daniel, "TR-10057-DR"))
    escobedo_clarissa = await _ensure_chart(db, "TR-10057-CD", lambda: _t2dm(phar, clarissa, "TR-10057-CD"))
    carmen = await _ensure_chart(db, "TR-10112-CD", lambda: _carmen(phar, clarissa))
    james = await _ensure_chart(db, "TR-10140-DR", lambda: _james(phar, daniel))
    linh = await _ensure_chart(db, "TR-10088-LO", lambda: _linh(pt, luis))

    _fill_rosa(rosa)
    _fill_elena(elena)
    _fill_marcus(marcus)
    _fill_hector(hector)
    _fill_priya(priya)
    _fill_omar(omar)
    _fill_keisha(keisha)
    _fill_tomas(tomas)
    _fill_nadine(nadine)
    _fill_sofia(sofia)
    _fill_deshawn(deshawn)
    for copy in (escobedo_ana, escobedo_sam, escobedo_daniel, escobedo_clarissa):
        _fill_t2dm(copy)
    _fill_carmen(carmen)
    _fill_james(james)
    _fill_linh(linh)
    maya, andre = await _ensure_cases(db, phar, pt, gerardo)
    await _demo_case_work(db, maya, andre, ana, clarissa, luis, gerardo, pharmacy, therapy)

    for practice in (rosa, elena, marcus, hector, priya, omar, keisha, tomas, nadine, sofia, deshawn):
        if not practice.snapshot:
            practice.snapshot = await _chart_snapshot(db, practice)

    await _ensure_appointment(db, escobedo_ana.id, datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc), "Diabetes follow-up", "Pharmacy clinic")
    await _ensure_appointment(db, escobedo_daniel.id, datetime(2026, 10, 20, 14, 0, tzinfo=timezone.utc), "A1C recheck", "Pharmacy clinic")
    await _ensure_appointment(db, carmen.id, datetime(2026, 10, 8, 16, 0, tzinfo=timezone.utc), "INR follow-up", "Anticoagulation clinic")
    await _ensure_appointment(db, marcus.id, datetime(2026, 9, 29, 14, 0, tzinfo=timezone.utc), "PT visit #5", "Physical Therapy")
    await _ensure_appointment(db, linh.id, datetime(2026, 10, 2, 11, 0, tzinfo=timezone.utc), "PT visit #2", "Physical Therapy")
    await _ensure_appointment(db, hector.id, datetime(2026, 10, 9, 10, 0, tzinfo=timezone.utc), "COPD inhaler review", "Pharmacy clinic")
    await _ensure_appointment(db, priya.id, datetime(2026, 10, 14, 13, 30, tzinfo=timezone.utc), "Thyroid and lipids", "Pharmacy clinic")
    await _ensure_appointment(db, omar.id, datetime(2026, 10, 16, 9, 0, tzinfo=timezone.utc), "CKD / diabetes labs", "Pharmacy clinic")
    await _ensure_appointment(db, keisha.id, datetime(2026, 10, 7, 15, 0, tzinfo=timezone.utc), "Asthma follow-up", "Pharmacy clinic")
    await _ensure_appointment(db, sofia.id, datetime(2026, 10, 3, 8, 30, tzinfo=timezone.utc), "PT visit #6", "Physical Therapy")
    await _ensure_appointment(db, deshawn.id, datetime(2026, 10, 6, 11, 30, tzinfo=timezone.utc), "Gait training", "Physical Therapy")

    if nursing:
        await _ensure_referral(db, escobedo_sam.id, nursing.id, gerardo.id, "Diabetes education and foot-care teaching.", "routine")
        await _ensure_referral(db, james.id, nursing.id, daniel.id, "Heart-failure daily-weight teaching.", "urgent")

    sam_note = await _ensure_note(
        db, escobedo_sam, sam, pharmacy, gerardo,
        status="pending_review", template_id="pharmacy_mtm",
        content={
            "reason": "Diabetes follow-up, elevated home glucose.",
            "med_experience": "Takes metformin in the morning, forgets ~2x/week. No cost issues.",
            "objective": "A1C 10.5%, FBG 212, SCr 0.9, eGFR 92. BP 138/86.",
            "dtp": "Needs additional therapy: A1C far above goal on metformin monotherapy at low dose. Adherence: missed doses.",
            "rationale": "A1C >10% on low-dose metformin; renal function allows titration.",
            "recommendations": "1. Increase metformin to 1000 mg twice daily over 4 weeks.\n2. Discuss adding a second agent.",
            "followup": "Recheck A1C in 3 months.",
        },
        diagnoses=[{"code": "E11.65", "label": "Type 2 diabetes mellitus with hyperglycemia"}],
        created=datetime(2026, 9, 22, 15, 2, tzinfo=timezone.utc),
        signed=datetime(2026, 9, 22, 15, 40, tzinfo=timezone.utc),
    )
    await _ensure_audit(db, sam.id, "chart.view", "patient", escobedo_sam.id, phar.id, datetime(2026, 9, 22, 15, 2, 11, tzinfo=timezone.utc))
    await _ensure_audit(db, sam.id, "note.sign_submit", "note", sam_note.id, phar.id, datetime(2026, 9, 22, 15, 40, 2, tzinfo=timezone.utc))

    ana_note = await _ensure_note(
        db, escobedo_ana, ana, pharmacy, gerardo,
        status="cosigned", template_id="pharmacy_mtm",
        content={
            "reason": "Type 2 diabetes follow-up.",
            "med_experience": "Metformin 500 mg daily. Misses weekend doses when she works doubles.",
            "objective": "A1C 10.5%, FBG 212, eGFR 92, BP 138/86, BMI 30.9.",
            "dtp": "Indication: additional therapy needed. Adherence: weekend missed doses.",
            "rationale": "Far from goal on low-dose metformin; kidneys allow titration and a second agent.",
            "recommendations": "1. Titrate metformin to 1000 mg BID.\n2. Start empagliflozin 10 mg daily if coverage allows.",
            "monitoring": "BMP in 2 weeks, A1C in 3 months, counsel on genital hygiene.",
            "education": "Missed-dose plan and sick-day rules.",
            "followup": "Pharmacy clinic in 4 weeks.",
        },
        diagnoses=[{"code": "E11.65", "label": "Type 2 diabetes mellitus with hyperglycemia"}],
        created=datetime(2026, 9, 18, 13, 10, tzinfo=timezone.utc),
        signed=datetime(2026, 9, 18, 14, 5, tzinfo=timezone.utc),
        cosigned=datetime(2026, 9, 19, 9, 15, tzinfo=timezone.utc),
        cosigned_by=gerardo,
    )
    await _ensure_comment(db, ana_note, gerardo, "cosigned", "Clear assessment. Follow the empagliflozin coverage check before the next visit.")
    await _ensure_addendum(db, ana_note, ana, "Patient's insurance confirmed empagliflozin on formulary with a PA.")

    daniel_note = await _ensure_note(
        db, escobedo_daniel, daniel, pharmacy, gerardo,
        status="returned", template_id="pharmacy_mtm",
        content={
            "reason": "High sugars.",
            "med_experience": "Takes metformin.",
            "objective": "A1C 10.5%.",
            "dtp": "Not at goal.",
            "rationale": "Needs a change.",
            "recommendations": "Increase metformin.",
            "followup": "Later.",
        },
        diagnoses=[{"code": "E11.65", "label": "Type 2 diabetes mellitus with hyperglycemia"}],
        created=datetime(2026, 9, 24, 16, 0, tzinfo=timezone.utc),
        signed=datetime(2026, 9, 24, 16, 20, tzinfo=timezone.utc),
        updated=datetime(2026, 9, 25, 10, 5, tzinfo=timezone.utc),
    )
    await _ensure_comment(
        db, daniel_note, gerardo, "returned",
        "Revise before resubmitting: (1) quantify missed doses and timing, (2) include SCr/eGFR before titrating metformin, (3) name a monitoring plan and a second-line option with rationale.",
    )
    await _ensure_audit(db, gerardo.id, "note.return", "note", daniel_note.id, phar.id, datetime(2026, 9, 25, 10, 5, tzinfo=timezone.utc))

    await _ensure_note(
        db, james, daniel, pharmacy, gerardo,
        status="draft", template_id="pharmacy_mtm",
        content={
            "reason": "Heart failure med review after a weight gain of 4 lb.",
            "med_experience": "Furosemide 40 mg daily. Sometimes takes it later so he can leave the house.",
            "objective": "BP 110/68, pulse 88, K 3.3 (L), SCr 1.4.",
        },
        diagnoses=[{"code": "I50.22", "label": "Chronic systolic (congestive) heart failure"}],
        created=datetime(2026, 9, 27, 8, 30, tzinfo=timezone.utc),
    )

    await _ensure_note(
        db, rosa, daniel, pharmacy, None,
        status="signed", template_id="pharmacy_mtm",
        content={
            "reason": "BP follow-up.",
            "med_experience": "Lisinopril 10 mg and amlodipine 5 mg every morning. No missed doses. Ankle swelling in the evening.",
            "objective": "BP 146/88, pulse 72, K 4.6, SCr 1.1.",
            "dtp": "Effectiveness: BP above goal. Safety: amlodipine may be contributing to edema.",
            "rationale": "On two agents; edema suggests amlodipine. Kidney function supports current lisinopril.",
            "recommendations": "1. Keep lisinopril 10 mg daily.\n2. Discuss amlodipine vs. an ACE/ARB adjustment with the clinic.",
            "followup": "Recheck BP in 2 weeks at the skills lab.",
        },
        diagnoses=[{"code": "I10", "label": "Essential (primary) hypertension"}],
        created=datetime(2026, 9, 21, 10, 0, tzinfo=timezone.utc),
        signed=datetime(2026, 9, 21, 10, 25, tzinfo=timezone.utc),
        mode="practice",
    )

    if therapy:
        linh_note = await _ensure_note(
            db, linh, luis, therapy, gerardo,
            status="returned", template_id="pt_daily_soap",
            content={
                "visit_number": "1",
                "subjective": "Pain 6/10 in the right low back after lifting. Worse sitting.",
                "measures": "Lumbar flexion limited, SLR negative.",
                "interventions": "Education and gentle mobility.",
                "progress": "First visit.",
                "plan": "See twice a week.",
            },
            diagnoses=[{"code": "M54.50", "label": "Low back pain, unspecified"}],
            created=datetime(2026, 9, 22, 8, 0, tzinfo=timezone.utc),
            signed=datetime(2026, 9, 22, 8, 35, tzinfo=timezone.utc),
            updated=datetime(2026, 9, 22, 17, 0, tzinfo=timezone.utc),
        )
        await _ensure_comment(
            db, linh_note, gerardo, "returned",
            "Add measurable goals (ROM, pain, sitting tolerance), red-flag screen, and parameters for the HEP.",
        )


async def _ensure_answer_key(db, patient: Patient, author: User, payload: dict) -> None:
    found = await db.scalar(select(CaseAnswerKey.id).where(CaseAnswerKey.patient_id == patient.id))
    if found is not None:
        return
    db.add(CaseAnswerKey(
        patient_id=patient.id,
        diagnoses=payload["diagnoses"],
        plan_points=payload["plan_points"],
        rationale=payload["rationale"],
        updated_by_id=author.id,
    ))


def _maya_key() -> dict:
    return {
        "diagnoses": [
            {
                "rank": 1,
                "code": "N39.0",
                "label": "Urinary tract infection, site not specified",
                "rationale": "Dysuria, frequency, and a positive leukocyte esterase point to a lower urinary tract infection.",
            },
            {
                "rank": 2,
                "code": "N30.00",
                "label": "Acute cystitis without hematuria",
                "rationale": "Suprapubic discomfort without fever or flank pain fits uncomplicated cystitis.",
            },
        ],
        "plan_points": [
            "Choose an antibiotic that avoids the sulfa allergy.",
            "Counsel on fluids and when to return for fever or flank pain.",
        ],
        "rationale": "Expected pharmacy workup for uncomplicated cystitis in a patient with a sulfa allergy and treated hypertension.",
    }


def _andre_key() -> dict:
    return {
        "diagnoses": [
            {
                "rank": 1,
                "code": "M54.50",
                "label": "Low back pain, unspecified",
                "rationale": "Mechanical low back pain after lifting, without red-flag neurologic symptoms.",
            },
            {
                "rank": 2,
                "code": "M54.41",
                "label": "Lumbago with sciatica, right side",
                "rationale": "Keep as a differential if the pain radiates below the knee. The story so far does not confirm it.",
            },
        ],
        "plan_points": [
            "Screen for cauda equina red flags before exercise.",
            "Start with activity as tolerated and hip-hinge coaching for lifting.",
        ],
        "rationale": "Expected PT evaluation for recent mechanical low back pain in a warehouse worker.",
    }


async def _demo_case_work(db, maya, andre, ana, clarissa, luis, gerardo, pharmacy, therapy) -> None:
    """Assigned copies with notes and section comments, so review shows the answer key."""
    for master in (maya, andre):
        await db.refresh(
            master,
            attribute_names=list(CHART_COLLECTIONS),
        )

    maya_ana = await _ensure_chart(db, "TR-CASE-MAYA-AR", lambda: _clone_case(db, maya, "TR-CASE-MAYA-AR", ana))
    andre_luis = await _ensure_chart(db, "TR-CASE-ANDRE-LO", lambda: _clone_case(db, andre, "TR-CASE-ANDRE-LO", luis))
    for copy in (maya_ana, andre_luis):
        await db.refresh(copy, attribute_names=["encounters"])

    ana_note = await _ensure_note(
        db, maya_ana, ana, pharmacy, gerardo,
        status="pending_review", template_id="pharmacy_mtm",
        content={
            "reason": "Burning when she urinates. Also has high blood pressure.",
            "med_experience": "Lisinopril 10 mg most mornings. No other medicines.",
            "objective": "BP 128/78. Urinalysis positive for leukocyte esterase.",
            "dtp": "Needs an antibiotic. Sulfa is fine if she has taken it before.",
            "rationale": "Hypertension is her chronic problem, so it should lead the list. Dysuria is new.",
            "recommendations": "Start Bactrim DS twice daily for 3 days. Continue lisinopril.",
            "monitoring": "Call if she feels worse.",
            "education": "Finish the antibiotic.",
            "followup": "Clinic if needed.",
        },
        diagnoses=[
            {"code": "I10", "label": "Essential (primary) hypertension"},
            {"code": "N39.0", "label": "Urinary tract infection, site not specified"},
        ],
        created=datetime(2026, 10, 20, 13, 10, tzinfo=timezone.utc),
        signed=datetime(2026, 10, 20, 13, 40, tzinfo=timezone.utc),
    )
    await _ensure_comment(
        db, ana_note, gerardo, "comment",
        "Add frequency and the absence of fever or flank pain. Those details decide uncomplicated cystitis.",
        "S",
    )
    await _ensure_comment(
        db, ana_note, gerardo, "comment",
        "List cystitis ahead of the chronic hypertension. The blood pressure is background, not why she came in.",
        "A",
    )
    await _ensure_comment(
        db, ana_note, gerardo, "comment",
        "She has a sulfa allergy. Name an antibiotic that avoids sulfa, with a dose, a duration, and what to do if she gets a fever or flank pain.",
        "P",
    )

    if therapy is None:
        return
    luis_note = await _ensure_note(
        db, andre_luis, luis, therapy, gerardo,
        status="pending_review", template_id="pt_daily_soap",
        content={
            "visit_number": "1",
            "subjective": "Low back pain for five days after lifting a box. Worse with sitting.",
            "measures": "Pain 6/10. Forward bend limited. No strength testing written down.",
            "interventions": "Taught him to rest and avoid lifting.",
            "progress": "First visit.",
            "plan": "Come back next week.",
        },
        diagnoses=[{"code": "M54.41", "label": "Lumbago with sciatica, right side"}],
        created=datetime(2026, 10, 20, 11, 0, tzinfo=timezone.utc),
        signed=datetime(2026, 10, 20, 11, 25, tzinfo=timezone.utc),
    )
    await _ensure_comment(
        db, luis_note, gerardo, "comment",
        "Ask about saddle anesthesia, bowel and bladder changes, and fever before you treat this as mechanical pain.",
        "S",
    )
    await _ensure_comment(
        db, luis_note, gerardo, "comment",
        "M54.50 fits this story. Sciatica stays a differential unless the pain goes below the knee.",
        "A",
    )
    await _ensure_comment(
        db, luis_note, gerardo, "comment",
        "Add a red-flag screen and one exercise with sets, reps, and a cue for how he should lift.",
        "P",
    )


_CHART_TREE = CHART_COLLECTIONS


async def _chart_snapshot(db, patient: Patient) -> dict:
    """Eager-load chart children before snapshotting (async session cannot lazy-load)."""
    await db.flush()  # keep pending child rows attached before refresh expires collections
    await db.refresh(patient, attribute_names=list(_CHART_TREE))
    return chart_snapshot(patient)


async def _clone_case(db, source: Patient, mrn: str, owner: User) -> Patient:
    await db.refresh(source, attribute_names=list(_CHART_TREE))
    chart = Patient(
        mrn=mrn,
        first_name=source.first_name,
        last_name=source.last_name,
        preferred_name=source.preferred_name,
        dob=source.dob,
        sex_at_birth=source.sex_at_birth,
        pronouns=source.pronouns,
        course_id=source.course_id,
        mode="assessment",
        case_key=source.case_key,
        source_patient_id=source.id,
        owner_id=owner.id,
        chief_complaint=source.chief_complaint,
        hpi=source.hpi,
        lifecycle=source.lifecycle,
        encounter_status="In progress",
        care_setting=source.care_setting,
        program=source.program,
        past_medical_history=source.past_medical_history,
        family_history=source.family_history,
        surgical_history=source.surgical_history,
        social_history=source.social_history,
        insurance_payer=source.insurance_payer,
        insurance_member_id=source.insurance_member_id,
        insurance_group_number=source.insurance_group_number,
        insurance_notes=source.insurance_notes,
        emergency_contact_name=source.emergency_contact_name,
        emergency_contact_phone=source.emergency_contact_phone,
        emergency_contact_relationship=source.emergency_contact_relationship,
        code_status=source.code_status,
        advance_directive_notes=source.advance_directive_notes,
        hipaa_on_file=bool(source.hipaa_on_file),
        hipaa_signed_at=source.hipaa_signed_at,
        hipaa_note=source.hipaa_note,
        snapshot=chart_snapshot(source),
        is_training=True,
        encounters=[make_encounter(
            visit_type=source.encounter.type if source.encounter else "Office visit",
            when=source.encounter.date if source.encounter else date(2026, 10, 20),
            status="In progress",
            care_setting=source.care_setting,
            chief_complaint=source.chief_complaint,
            unit=source.unit,
            room=source.room,
            bed=source.bed,
        )],
    )
    for item in source.recorded_allergies:
        chart.allergies.append(
            Allergy(substance=item.substance, reaction=item.reaction, severity=item.severity, category=item.category)
        )
    for item in source.medications:
        chart.medications.append(Medication(
            name=item.name, dose=item.dose, route=item.route, frequency=item.frequency,
            indication=item.indication, adherence=item.adherence, access_cost=item.access_cost,
            is_compound=bool(item.is_compound),
            compound_ingredients=item.compound_ingredients,
            compound_vehicle=item.compound_vehicle,
            compound_reason=item.compound_reason,
        ))
    for item in source.problems:
        chart.problems.append(Problem(code=item.code, description=item.description, since=item.since))
    for item in source.labs:
        chart.labs.append(LabResult(
            name=item.name, value=item.value, unit=item.unit, reference_range=item.reference_range,
            flag=item.flag, collected_at=item.collected_at,
        ))
    for item in source.vitals:
        chart.vitals.append(Vital(
            label=item.label, value=item.value, recorded_at=item.recorded_at,
            recorded_by_name=item.recorded_by_name, status=item.status or "recorded",
        ))
    for item in source.lung_sounds:
        chart.lung_sounds.append(LungSound(
            location=item.location, finding=item.finding, notes=item.notes,
            recorded_at=item.recorded_at, recorded_by_name=item.recorded_by_name,
            status=item.status or "recorded",
        ))
    return chart


async def _ensure_chart(db, mrn: str, factory) -> Patient:
    found = await db.scalar(select(Patient).where(Patient.mrn == mrn))
    if found:
        return found
    chart = factory()
    if asyncio.iscoroutine(chart):
        chart = await chart
    db.add(chart)
    await db.flush()
    return chart


async def _ensure_appointment(db, patient_id, when, kind, with_whom) -> None:
    found = await db.scalar(
        select(Appointment.id).where(Appointment.patient_id == patient_id, Appointment.kind == kind)
    )
    if found is None:
        db.add(Appointment(patient_id=patient_id, when=when, kind=kind, with_whom=with_whom))


async def _ensure_referral(db, patient_id, discipline_id, created_by_id, reason, urgency) -> None:
    found = await db.scalar(
        select(Referral.id).where(Referral.patient_id == patient_id, Referral.reason == reason)
    )
    if found is None:
        db.add(Referral(
            patient_id=patient_id, to_discipline_id=discipline_id, reason=reason,
            urgency=urgency, created_by_id=created_by_id,
        ))


async def _ensure_note(
    db, patient: Patient, author: User, discipline, reviewer: User | None, *,
    status: str, template_id: str, content: dict, diagnoses: list, created: datetime,
    signed: datetime | None = None, updated: datetime | None = None,
    cosigned: datetime | None = None, cosigned_by: User | None = None, mode: str | None = None,
) -> ClinicalNote:
    found = await db.scalar(
        select(ClinicalNote).where(
            ClinicalNote.patient_id == patient.id,
            ClinicalNote.author_id == author.id,
            ClinicalNote.status == status,
        )
    )
    if found:
        return found
    note = ClinicalNote(
        patient_id=patient.id,
        encounter_id=patient.encounter.id,
        template_id=template_id,
        author_id=author.id,
        discipline_id=discipline.id,
        mode=mode or patient.mode,
        status=status,
        version=3 if status != "draft" else 1,
        content=content,
        diagnoses=diagnoses,
        routed_to_id=reviewer.id if reviewer else None,
        signed_at=signed,
        cosigned_at=cosigned,
        cosigned_by_id=cosigned_by.id if cosigned_by else None,
        created_at=created,
        updated_at=updated or signed or created,
    )
    db.add(note)
    await db.flush()
    return note


async def _ensure_comment(
    db, note: ClinicalNote, author: User, kind: str, body: str, section_id: str | None = None,
) -> None:
    found = await db.scalar(
        select(NoteComment.id).where(
            NoteComment.note_id == note.id,
            NoteComment.kind == kind,
            NoteComment.body == body,
            NoteComment.section_id == section_id if section_id else NoteComment.section_id.is_(None),
        )
    )
    if found is None:
        db.add(NoteComment(
            note_id=note.id, author_id=author.id, body=body, kind=kind,
            section_id=section_id, created_at=note.updated_at,
        ))


async def _ensure_addendum(db, note: ClinicalNote, author: User, body: str) -> None:
    found = await db.scalar(
        select(NoteAddendum.id).where(NoteAddendum.note_id == note.id, NoteAddendum.body == body)
    )
    if found is None:
        db.add(NoteAddendum(note_id=note.id, author_id=author.id, body=body, created_at=note.cosigned_at or note.updated_at))


async def _ensure_audit(db, actor_id, action, entity_type, entity_id, course_id, when) -> None:
    found = await db.scalar(
        select(AuditEvent.id).where(
            AuditEvent.actor_user_id == actor_id,
            AuditEvent.action == action,
            AuditEvent.entity_id == str(entity_id),
        )
    )
    if found is None:
        db.add(AuditEvent(
            occurred_at=when, actor_user_id=actor_id, action=action, entity_type=entity_type,
            entity_id=str(entity_id), result="ok", course_id=course_id,
        ))


_FOOD_ALLERGIES = {"Shellfish"}
_ENV_ALLERGIES = {"Cats", "Latex", "Iodine contrast"}
_BASELINE_VITAL = datetime(2026, 10, 6, 15, tzinfo=timezone.utc)


def _allergy_category(substance: str) -> str:
    if substance in _FOOD_ALLERGIES:
        return "food"
    if substance in _ENV_ALLERGIES:
        return "environmental"
    return "medication"


def _normalize_vital(label: str, value: str) -> str:
    text = value.strip()
    if label == "BP" and "mmHg" not in text:
        return f"{text} mmHg"
    if label == "Pulse" and "bpm" not in text:
        return f"{text} bpm"
    if label == "Temp" and text.upper().endswith("F"):
        return "37.0 °C"
    return text


def _guide_for(filename: str) -> dict:
    if filename.startswith("PT-"):
        criteria = [
            ("subjective", "Patient report", "Patient-reported symptoms, functional limits, and response to the prior session."),
            ("objective", "Skilled interventions & measures", "Interventions, assistance level, and objective measures."),
            ("assessment", "Clinical reasoning", "Progress toward goals and the skilled need for continued therapy."),
            ("plan", "Plan of care", "Next-session focus, home program, and follow-up."),
            ("safety", "Safety & documentation standards", "Precautions addressed and language appropriate for the record."),
        ]
    else:
        criteria = [
            ("s", "Subjective", "Chief concern, history, adherence, and context that affect the plan."),
            ("o", "Objective", "Vitals, exam, labs, and current medications with doses."),
            ("a", "Assessment", "Prioritized problems and drug-therapy issues linked to the findings."),
            ("p", "Plan", "Actions per problem, counseling, and follow-up timing."),
            ("safety", "Safety & professionalism", "Allergy checks, no fabricated data, and clear attribution."),
        ]
    return {
        "file_name": filename,
        "criteria": [{"id": item_id, "label": label, "detail": detail, "max_points": 20} for item_id, label, detail in criteria],
    }


def _maybe_allergy(chart: Patient, substance: str, reaction: str | None = None, severity: str | None = None) -> None:
    if not any(row.substance == substance for row in chart.allergies):
        chart.allergies.append(
            Allergy(substance=substance, reaction=reaction, severity=severity, category=_allergy_category(substance))
        )


def _maybe_med(chart: Patient, name: str, **kwargs) -> None:
    existing = next((row for row in chart.medications if row.name == name), None)
    if existing is None:
        chart.medications.append(Medication(name=name, **kwargs))
        return
    for key, value in kwargs.items():
        if value is None:
            continue
        if getattr(existing, key, None) in (None, "", False):
            setattr(existing, key, value)


def _maybe_problem(chart: Patient, description: str, code: str | None = None, since: str | None = None) -> None:
    if not any(row.description == description for row in chart.problems):
        chart.problems.append(Problem(code=code, description=description, since=since))


def _maybe_lab(chart: Patient, name: str, collected_at: date, **kwargs) -> None:
    if not any(row.name == name and row.collected_at == collected_at for row in chart.labs):
        chart.labs.append(LabResult(name=name, collected_at=collected_at, **kwargs))


def _maybe_vital(chart: Patient, label: str, value: str) -> None:
    value = _normalize_vital(label, value)
    if not any(row.label == label for row in chart.vitals):
        chart.vitals.append(Vital(
            label=label, value=value, recorded_at=_BASELINE_VITAL, recorded_by_name="Chart baseline",
        ))


def _maybe_lung(chart: Patient, location: str, finding: str, notes: str | None = None) -> None:
    if any(row.location == location and (row.status or "recorded") == "recorded" for row in chart.lung_sounds):
        return
    chart.lung_sounds.append(
        LungSound(
            location=location,
            finding=finding,
            notes=notes,
            recorded_at=_BASELINE_VITAL,
            recorded_by_name="Chart baseline",
            status="recorded",
        )
    )


def _contacts(
    chart: Patient,
    *,
    payer=None,
    member=None,
    group=None,
    em_name=None,
    em_phone=None,
    em_rel=None,
    code_status="Full code",
    advance_notes=None,
    hipaa=True,
) -> None:
    if payer and not chart.insurance_payer:
        chart.insurance_payer = payer
    if member and not chart.insurance_member_id:
        chart.insurance_member_id = member
    if group and not chart.insurance_group_number:
        chart.insurance_group_number = group
    if em_name and not chart.emergency_contact_name:
        chart.emergency_contact_name = em_name
    if em_phone and not chart.emergency_contact_phone:
        chart.emergency_contact_phone = em_phone
    if em_rel and not chart.emergency_contact_relationship:
        chart.emergency_contact_relationship = em_rel
    if code_status and not chart.code_status:
        chart.code_status = code_status
    if advance_notes and not chart.advance_directive_notes:
        chart.advance_directive_notes = advance_notes
    if hipaa and not chart.hipaa_on_file:
        chart.hipaa_on_file = True
        chart.hipaa_signed_at = chart.hipaa_signed_at or _BASELINE_VITAL
        chart.hipaa_note = chart.hipaa_note or "Simulated HIPAA acknowledgment on file."


def _rosa(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20001", first="Rosa", last="Villalobos", preferred="Rosie", dob="1958-07-02", sex="Female",
        pronouns="she/her", course=course, mode="practice", case_key="practice_a", label="Practice: Hypertension",
        cc="Blood pressure check and medication review.",
        hpi="68-year-old female with hypertension here for a 3-month follow-up. Reports occasional ankle swelling in the evenings. Home readings 140s/80s. Takes both BP pills with breakfast.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Sister: stroke at 70. Mother: hypertension.", surgical="Cholecystectomy (2004). Cataract OU (2019).",
        social="Widowed, lives alone. Former smoker, quit 2001 (30 pack-years). No alcohol. Walks the dog daily.",
        encounter_type="Office visit",
        payer="Medicare", member="1EG4-TE8-MK72", group="MED-A",
        em_name="Elena Villalobos", em_phone="915-555-0144", em_rel="Daughter",
    )
    _fill_rosa(chart)
    return chart


def _fill_rosa(chart: Patient) -> None:
    _contacts(chart, payer="Medicare", member="1EG4-TE8-MK72", group="MED-A",
              em_name="Elena Villalobos", em_phone="915-555-0144", em_rel="Daughter")
    for location in ("RUL", "RML", "RLL", "LUL", "LLL"):
        _maybe_lung(chart, location, "clear")
    _maybe_allergy(chart, "Sulfa drugs", "Rash", "mild")
    _maybe_allergy(chart, "Shellfish", "Hives", "moderate")
    _maybe_med(chart, "Lisinopril", dose="10 mg", route="PO", frequency="Once daily", indication="Hypertension", adherence="Takes every morning")
    _maybe_med(chart, "Amlodipine", dose="5 mg", route="PO", frequency="Once daily", indication="Hypertension", adherence="Takes every morning")
    _maybe_med(chart, "Hydrochlorothiazide", dose="12.5 mg", route="PO", frequency="Once daily", indication="Hypertension", adherence="Takes every morning")
    _maybe_med(chart, "Atorvastatin", dose="20 mg", route="PO", frequency="Once daily at bedtime", indication="Hyperlipidemia")
    _maybe_med(chart, "Aspirin", dose="81 mg", route="PO", frequency="Once daily", indication="Primary prevention")
    _maybe_med(
        chart,
        "Omeprazole (compounded)",
        dose="20 mg",
        route="PO",
        frequency="Once daily",
        indication="GERD",
        is_compound=True,
        compound_ingredients="Omeprazole 20 mg",
        compound_vehicle="Gluten-free capsule",
        compound_reason="Celiac disease — avoid commercial capsules that may contain gluten or starch fillers.",
    )
    _maybe_problem(chart, "Essential hypertension", code="I10", since="2012")
    _maybe_problem(chart, "Celiac disease", code="K90.0")
    _maybe_problem(chart, "Hyperlipidemia", code="E78.5", since="2018")
    _maybe_problem(chart, "Lower extremity edema", code="R60.0")
    collected = date(2026, 9, 10)
    _maybe_lab(chart, "Potassium", collected, value="4.6", unit="mmol/L", reference_range="3.5–5.1")
    _maybe_lab(chart, "Serum creatinine", collected, value="1.1", unit="mg/dL", reference_range="0.6–1.1")
    _maybe_lab(chart, "eGFR", collected, value="52", unit="mL/min/1.73m²", reference_range=">60", flag="L")
    _maybe_lab(chart, "Sodium", collected, value="138", unit="mmol/L", reference_range="136–145")
    _maybe_lab(chart, "LDL cholesterol", collected, value="118", unit="mg/dL", reference_range="<100", flag="H")
    _maybe_vital(chart, "BP", "146/88 mmHg")
    _maybe_vital(chart, "Pulse", "72 bpm")
    _maybe_vital(chart, "Temp", "36.7 °C")
    _maybe_vital(chart, "SpO₂", "97%")
    _maybe_vital(chart, "Weight", "71 kg")
    _maybe_vital(chart, "Height", "160 cm")
    _maybe_vital(chart, "BMI", "27.7")


def _elena(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20003", first="Elena", last="Salazar", preferred=None, dob="1949-11-08", sex="Female",
        pronouns="she/her", course=course, mode="practice", case_key="practice_c", label="Practice: Anticoagulation",
        cc="Warfarin teaching after a new DVT.",
        hpi="76-year-old female started on warfarin 5 days ago for a right-leg DVT. First clinic INR today. Using a pillbox. Diet includes spinach 3–4 nights a week.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Brother: VTE at 62.", surgical="Right hip replacement (2021).",
        social="Lives with daughter. Rare alcohol. Never smoker.",
        encounter_type="Anticoagulation visit",
        payer="Medicare Advantage", member="MA-88421", group="UHC-ELP",
        em_name="Sofia Salazar", em_phone="915-555-0190", em_rel="Daughter",
    )
    _fill_elena(chart)
    return chart


def _fill_elena(chart: Patient) -> None:
    _contacts(chart, payer="Medicare Advantage", member="MA-88421", group="UHC-ELP",
              em_name="Sofia Salazar", em_phone="915-555-0190", em_rel="Daughter")
    _maybe_allergy(chart, "NSAIDs", "GI bleed", "severe")
    _maybe_med(chart, "Warfarin", dose="5 mg", route="PO", frequency="Once daily in the evening", indication="DVT", adherence="No missed doses")
    _maybe_med(chart, "Acetaminophen", dose="500 mg", route="PO", frequency="Every 8 hours as needed", indication="Hip pain")
    _maybe_med(chart, "Pantoprazole", dose="40 mg", route="PO", frequency="Once daily", indication="GI protection")
    _maybe_med(chart, "Calcium + vitamin D", dose="600 mg/400 IU", route="PO", frequency="Twice daily", indication="Bone health")
    _maybe_problem(chart, "Acute embolism and thrombosis of unspecified deep veins of right lower extremity", code="I82.401", since="2026-09")
    _maybe_problem(chart, "Long term (current) use of anticoagulants", code="Z79.01")
    _maybe_problem(chart, "Presence of right artificial hip joint", code="Z96.641", since="2021")
    _maybe_lab(chart, "INR", date(2026, 9, 26), value="1.4", unit="", reference_range="2.0–3.0", flag="L")
    _maybe_lab(chart, "Hemoglobin", date(2026, 9, 26), value="12.1", unit="g/dL", reference_range="12.0–16.0")
    _maybe_lab(chart, "Platelets", date(2026, 9, 26), value="248", unit="K/µL", reference_range="150–400")
    _maybe_vital(chart, "BP", "132/78 mmHg")
    _maybe_vital(chart, "Pulse", "76 bpm")
    _maybe_vital(chart, "Weight", "64 kg")
    _maybe_vital(chart, "SpO₂", "96%")


def _marcus(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20002", first="Marcus", last="Hill", preferred=None, dob="1992-01-19", sex="Male", pronouns="he/him",
        course=course, mode="practice", case_key="practice_b", label="Practice: Knee rehab",
        cc="Right knee stiffness 6 weeks after ACL reconstruction.",
        hpi="34-year-old male, 6 weeks post right ACL reconstruction. Pain 3/10 with stairs. Walking without crutches. Quad lag on straight-leg raise.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient", program="Plan of care active",
        family="Father: OA of the knee.", surgical="Right ACL reconstruction (Aug 2026).",
        social="Recreational soccer player. Office job. Never smoker.",
        encounter_type="PT visit #4",
        payer="Blue Cross Community", member="BC-44019", group="UTEP-STAFF",
        em_name="Maya Hill", em_phone="915-555-0112", em_rel="Spouse",
    )
    _fill_marcus(chart)
    return chart


def _fill_marcus(chart: Patient) -> None:
    _contacts(chart, payer="Blue Cross Community", member="BC-44019", group="UTEP-STAFF",
              em_name="Maya Hill", em_phone="915-555-0112", em_rel="Spouse")
    _maybe_allergy(chart, "Latex", "Contact rash", "mild")
    _maybe_med(chart, "Ibuprofen", dose="400 mg", route="PO", frequency="Every 8 hours as needed", indication="Knee pain")
    _maybe_med(chart, "Acetaminophen", dose="500 mg", route="PO", frequency="Every 6 hours as needed", indication="Pain")
    _maybe_problem(chart, "Status post right ACL reconstruction", since="2026-08")
    _maybe_problem(chart, "Muscle weakness of right lower limb", code="M62.81")
    _maybe_vital(chart, "BP", "122/78 mmHg")
    _maybe_vital(chart, "Pulse", "64 bpm")
    _maybe_vital(chart, "Weight", "82 kg")
    _maybe_vital(chart, "Height", "183 cm")
    _maybe_vital(chart, "Pain", "3/10")


def _hector(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20004", first="Hector", last="Morales", preferred=None, dob="1955-03-22", sex="Male",
        pronouns="he/him", course=course, mode="practice", case_key="practice_copd", label="Practice: COPD",
        cc="Short of breath and inhaler technique check.",
        hpi="71-year-old male with COPD. Using albuterol 4–5 times most days. Woke twice last week coughing. Continues to smoke ½ pack/day. No fever.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Father: lung cancer.", surgical="None.",
        social="Lives with wife. Current smoker 40 pack-years. Rare alcohol.",
        encounter_type="COPD clinic",
        payer="Medicare", member="1EG4-HM9-KX11", group="MED-B",
        em_name="Rosa Morales", em_phone="915-555-0177", em_rel="Spouse",
    )
    _fill_hector(chart)
    return chart


def _fill_hector(chart: Patient) -> None:
    _contacts(chart, payer="Medicare", member="1EG4-HM9-KX11", group="MED-B",
              em_name="Rosa Morales", em_phone="915-555-0177", em_rel="Spouse")
    _maybe_allergy(chart, "Penicillin", "Anaphylaxis", "severe")
    _maybe_med(chart, "Albuterol HFA", dose="90 mcg", route="Inh", frequency="2 puffs every 4–6 hours as needed", indication="Dyspnea", adherence="Uses 4–5 times/day")
    _maybe_med(chart, "Tiotropium", dose="18 mcg", route="Inh", frequency="Once daily", indication="COPD", adherence="Misses weekend doses")
    _maybe_med(chart, "Budesonide/formoterol", dose="160/4.5 mcg", route="Inh", frequency="2 puffs twice daily", indication="COPD")
    _maybe_med(chart, "Prednisone", dose="5 mg", route="PO", frequency="Once daily", indication="Recent exacerbation")
    _maybe_problem(chart, "COPD with (acute) exacerbation", code="J44.1", since="2014")
    _maybe_problem(chart, "Nicotine dependence, cigarettes", code="F17.210")
    _maybe_lab(chart, "Eosinophils", date(2026, 9, 12), value="180", unit="cells/µL", reference_range="<500")
    _maybe_vital(chart, "BP", "136/84 mmHg")
    _maybe_vital(chart, "Pulse", "92 bpm")
    _maybe_vital(chart, "RR", "22 /min")
    _maybe_vital(chart, "SpO₂", "91%")
    _maybe_vital(chart, "Weight", "68 kg")


def _priya(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20005", first="Priya", last="Nair", preferred=None, dob="1978-06-14", sex="Female",
        pronouns="she/her", course=course, mode="practice", case_key="practice_thyroid", label="Practice: Thyroid",
        cc="Fatigue, weight gain, and lipid results.",
        hpi="48-year-old female with hypothyroidism on levothyroxine 75 mcg. Tired, cold, and up 6 lb since June. Last TSH was high. Also here for a statin start discussion.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Mother: hypothyroidism. Father: MI at 58.", surgical="C-section (2012).",
        social="Works nights in a call center. Vegetarian. No tobacco. Wine on weekends.",
        encounter_type="Office visit",
        payer="El Paso Health", member="EPH-22910", group="HOSP-RN",
        em_name="Arjun Nair", em_phone="915-555-0166", em_rel="Spouse",
    )
    _fill_priya(chart)
    return chart


def _fill_priya(chart: Patient) -> None:
    _contacts(chart, payer="El Paso Health", member="EPH-22910", group="HOSP-RN",
              em_name="Arjun Nair", em_phone="915-555-0166", em_rel="Spouse")
    _maybe_allergy(chart, "Iodine contrast", "Itching", "mild")
    _maybe_med(chart, "Levothyroxine", dose="75 mcg", route="PO", frequency="Once daily on empty stomach", indication="Hypothyroidism", adherence="Takes most mornings")
    _maybe_med(chart, "Omeprazole", dose="20 mg", route="PO", frequency="Once daily", indication="GERD")
    _maybe_med(chart, "Ethinyl estradiol/norgestimate", dose="35 mcg/0.25 mg", route="PO", frequency="Once daily", indication="Contraception")
    _maybe_problem(chart, "Hypothyroidism", code="E03.9", since="2019")
    _maybe_problem(chart, "Pure hypercholesterolemia", code="E78.00")
    _maybe_problem(chart, "GERD", code="K21.9")
    collected = date(2026, 9, 18)
    _maybe_lab(chart, "TSH", collected, value="8.4", unit="mIU/L", reference_range="0.4–4.0", flag="H")
    _maybe_lab(chart, "Free T4", collected, value="0.7", unit="ng/dL", reference_range="0.8–1.8", flag="L")
    _maybe_lab(chart, "LDL cholesterol", collected, value="162", unit="mg/dL", reference_range="<100", flag="H")
    _maybe_lab(chart, "HDL cholesterol", collected, value="48", unit="mg/dL", reference_range=">50", flag="L")
    _maybe_lab(chart, "Triglycerides", collected, value="178", unit="mg/dL", reference_range="<150", flag="H")
    _maybe_vital(chart, "BP", "128/82 mmHg")
    _maybe_vital(chart, "Pulse", "58 bpm")
    _maybe_vital(chart, "Weight", "79 kg")
    _maybe_vital(chart, "Height", "163 cm")
    _maybe_vital(chart, "BMI", "29.7")


def _omar(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20006", first="Omar", last="Haddad", preferred=None, dob="1964-11-02", sex="Male",
        pronouns="he/him", course=course, mode="practice", case_key="practice_ckd", label="Practice: CKD and diabetes",
        cc="Diabetes and kidney-function follow-up.",
        hpi="61-year-old male with type 2 diabetes and CKD. Metformin 1000 mg BID. Occasional foamy urine. Home fasting glucose 140–180. No chest pain.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Brother: ESRD. Mother: type 2 diabetes.", surgical="Left eye cataract (2024).",
        social="Owns a small market. Former smoker, quit 2018. No alcohol.",
        encounter_type="CKD / diabetes visit",
        payer="Medicaid", member="TXM-77120", group="STAR",
        em_name="Layla Haddad", em_phone="915-555-0133", em_rel="Spouse",
    )
    _fill_omar(chart)
    return chart


def _fill_omar(chart: Patient) -> None:
    _contacts(chart, payer="Medicaid", member="TXM-77120", group="STAR",
              em_name="Layla Haddad", em_phone="915-555-0133", em_rel="Spouse")
    _maybe_allergy(chart, "ACE inhibitors", "Angioedema", "severe")
    _maybe_med(chart, "Metformin", dose="1000 mg", route="PO", frequency="Twice daily", indication="Type 2 diabetes", adherence="Rare missed lunch dose")
    _maybe_med(chart, "Losartan", dose="50 mg", route="PO", frequency="Once daily", indication="Hypertension / CKD")
    _maybe_med(chart, "Empagliflozin", dose="10 mg", route="PO", frequency="Once daily", indication="CKD / diabetes")
    _maybe_med(chart, "Atorvastatin", dose="40 mg", route="PO", frequency="Once daily at bedtime", indication="ASCVD prevention")
    _maybe_med(chart, "Insulin glargine", dose="18 units", route="SQ", frequency="Once daily at bedtime", indication="Type 2 diabetes")
    _maybe_problem(chart, "Type 2 diabetes mellitus with chronic kidney disease", code="E11.22", since="2012")
    _maybe_problem(chart, "CKD stage 3", code="N18.30", since="2022")
    _maybe_problem(chart, "Essential hypertension", code="I10")
    collected = date(2026, 9, 20)
    _maybe_lab(chart, "Hemoglobin A1C", collected, value="8.7", unit="%", reference_range="4.0–5.6", flag="H")
    _maybe_lab(chart, "Serum creatinine", collected, value="1.8", unit="mg/dL", reference_range="0.7–1.3", flag="H")
    _maybe_lab(chart, "eGFR", collected, value="41", unit="mL/min/1.73m²", reference_range=">60", flag="L")
    _maybe_lab(chart, "Potassium", collected, value="5.2", unit="mmol/L", reference_range="3.5–5.1", flag="H")
    _maybe_lab(chart, "UACR", collected, value="180", unit="mg/g", reference_range="<30", flag="H")
    _maybe_vital(chart, "BP", "148/90 mmHg")
    _maybe_vital(chart, "Pulse", "80 bpm")
    _maybe_vital(chart, "Weight", "96 kg")
    _maybe_vital(chart, "BMI", "31.4")


def _keisha(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20007", first="Keisha", last="Brooks", preferred=None, dob="1995-08-09", sex="Female",
        pronouns="she/her", course=course, mode="practice", case_key="practice_asthma", label="Practice: Asthma control",
        cc="Asthma flare after a dusty move, also wants to talk about anxiety meds.",
        hpi="31-year-old female with asthma. Rescue inhaler 3 nights this week. Peak flow down from personal best. Started sertraline 4 weeks ago, nausea the first week.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Mother: asthma. Sister: GAD.", surgical="None.",
        social="Graduate student. Never smoker. Occasional vape with friends. Cat at home.",
        encounter_type="Urgent follow-up",
        payer="Student Health Plan", member="SHP-31088", group="UTEP-STU",
        em_name="Denise Brooks", em_phone="915-555-0188", em_rel="Mother",
    )
    _fill_keisha(chart)
    return chart


def _fill_keisha(chart: Patient) -> None:
    _contacts(chart, payer="Student Health Plan", member="SHP-31088", group="UTEP-STU",
              em_name="Denise Brooks", em_phone="915-555-0188", em_rel="Mother")
    _maybe_allergy(chart, "Aspirin", "Wheeze", "moderate")
    _maybe_allergy(chart, "Cats", "Sneezing", "mild")
    _maybe_med(chart, "Albuterol HFA", dose="90 mcg", route="Inh", frequency="2 puffs every 4 hours as needed", indication="Asthma", adherence="Used 8 puffs yesterday")
    _maybe_med(chart, "Fluticasone", dose="110 mcg", route="Inh", frequency="2 puffs twice daily", indication="Asthma", adherence="Skips nights when she feels well")
    _maybe_med(chart, "Montelukast", dose="10 mg", route="PO", frequency="Once daily at bedtime", indication="Asthma")
    _maybe_med(chart, "Sertraline", dose="50 mg", route="PO", frequency="Once daily", indication="Generalized anxiety")
    _maybe_med(chart, "Ethinyl estradiol/norethindrone", dose="20 mcg/1 mg", route="PO", frequency="Once daily", indication="Contraception")
    _maybe_problem(chart, "Uncomplicated asthma", code="J45.909", since="childhood")
    _maybe_problem(chart, "Generalized anxiety disorder", code="F41.1", since="2024")
    _maybe_problem(chart, "Allergic rhinitis", code="J30.9")
    _maybe_vital(chart, "BP", "118/74 mmHg")
    _maybe_vital(chart, "Pulse", "96 bpm")
    _maybe_vital(chart, "RR", "20 /min")
    _maybe_vital(chart, "SpO₂", "96%")
    _maybe_vital(chart, "Peak flow", "280 L/min")


def _tomas(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20008", first="Tomas", last="Alvarez", preferred="Tommy", dob="1969-12-01", sex="Male",
        pronouns="he/him", course=course, mode="practice", case_key="practice_gout", label="Practice: Gout",
        cc="Right great-toe pain overnight. Wants to know if he can take more ibuprofen.",
        hpi="56-year-old male with recurrent gout. Red, hot first MTP, can't put a shoe on. Beer at a wedding Saturday. On HCTZ for BP.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Father: gout.", surgical="None.",
        social="Construction supervisor. Drinks beer on weekends. Never smoker.",
        encounter_type="Acute visit",
        payer="Cigna", member="CG-90144", group="CON-TX",
        em_name="Maria Alvarez", em_phone="915-555-0129", em_rel="Spouse",
    )
    _fill_tomas(chart)
    return chart


def _fill_tomas(chart: Patient) -> None:
    _contacts(chart, payer="Cigna", member="CG-90144", group="CON-TX",
              em_name="Maria Alvarez", em_phone="915-555-0129", em_rel="Spouse")
    _maybe_allergy(chart, "Allopurinol", "Rash", "moderate")
    _maybe_med(chart, "Ibuprofen", dose="800 mg", route="PO", frequency="Three times daily", indication="Gout pain", adherence="Took 2 extra tablets last night")
    _maybe_med(chart, "Hydrochlorothiazide", dose="25 mg", route="PO", frequency="Once daily", indication="Hypertension")
    _maybe_med(chart, "Lisinopril", dose="20 mg", route="PO", frequency="Once daily", indication="Hypertension")
    _maybe_med(chart, "Colchicine", dose="0.6 mg", route="PO", frequency="As directed for flares", indication="Gout", adherence="Ran out 2 weeks ago")
    _maybe_problem(chart, "Gout, unspecified", code="M10.9", since="2017")
    _maybe_problem(chart, "Essential hypertension", code="I10")
    _maybe_problem(chart, "Obesity, class 1", code="E66.9")
    collected = date(2026, 9, 28)
    _maybe_lab(chart, "Uric acid", collected, value="9.1", unit="mg/dL", reference_range="3.5–7.2", flag="H")
    _maybe_lab(chart, "Serum creatinine", collected, value="1.2", unit="mg/dL", reference_range="0.7–1.3")
    _maybe_lab(chart, "eGFR", collected, value="72", unit="mL/min/1.73m²", reference_range=">60")
    _maybe_vital(chart, "BP", "152/94 mmHg")
    _maybe_vital(chart, "Pulse", "88 bpm")
    _maybe_vital(chart, "Temp", "37.4 °C")
    _maybe_vital(chart, "Weight", "104 kg")
    _maybe_vital(chart, "BMI", "33.8")


def _nadine(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20009", first="Nadine", last="Chen", preferred=None, dob="1941-01-17", sex="Female",
        pronouns="she/her", course=course, mode="practice", case_key="practice_geriatric", label="Practice: Geriatric polypharmacy",
        cc="Confusion and burning with urination. Family brought a bag of bottles.",
        hpi="85-year-old female from assisted living with 2 days of dysuria and new confusion. Fall last month, no fracture. Daughter is unsure which pills she actually takes.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Daughter is historian. No known CAD.", surgical="TKA right (2016). Pacemaker (2020).",
        social="Assisted living. Widowed. No tobacco or alcohol.",
        encounter_type="Geriatric visit",
        payer="Medicare", member="1EG4-NC2-PQ55", group="MED-A",
        em_name="Grace Chen", em_phone="915-555-0104", em_rel="Daughter",
    )
    _fill_nadine(chart)
    return chart


def _fill_nadine(chart: Patient) -> None:
    _contacts(chart, payer="Medicare", member="1EG4-NC2-PQ55", group="MED-A",
              em_name="Grace Chen", em_phone="915-555-0104", em_rel="Daughter")
    _maybe_allergy(chart, "Codeine", "Confusion", "moderate")
    _maybe_med(chart, "Donepezil", dose="10 mg", route="PO", frequency="Once daily at bedtime", indication="Dementia")
    _maybe_med(chart, "Metoprolol succinate", dose="50 mg", route="PO", frequency="Once daily", indication="AF / rate control")
    _maybe_med(chart, "Apixaban", dose="2.5 mg", route="PO", frequency="Twice daily", indication="Atrial fibrillation")
    _maybe_med(chart, "Oxybutynin", dose="5 mg", route="PO", frequency="Twice daily", indication="Overactive bladder")
    _maybe_med(chart, "Diphenhydramine", dose="25 mg", route="PO", frequency="At bedtime as needed", indication="Sleep")
    _maybe_med(chart, "Omeprazole", dose="20 mg", route="PO", frequency="Once daily", indication="GERD")
    _maybe_med(chart, "Vitamin D3", dose="2000 IU", route="PO", frequency="Once daily", indication="Deficiency")
    _maybe_problem(chart, "Urinary tract infection, site not specified", code="N39.0")
    _maybe_problem(chart, "Unspecified dementia, unspecified severity, with behavioral disturbance", code="F03.918", since="2021")
    _maybe_problem(chart, "Unspecified atrial fibrillation", code="I48.91")
    _maybe_problem(chart, "History of falling", code="Z91.81")
    collected = date(2026, 9, 29)
    _maybe_lab(chart, "WBC", collected, value="13.2", unit="K/µL", reference_range="4.0–11.0", flag="H")
    _maybe_lab(chart, "Sodium", collected, value="132", unit="mmol/L", reference_range="136–145", flag="L")
    _maybe_lab(chart, "Serum creatinine", collected, value="1.3", unit="mg/dL", reference_range="0.6–1.1", flag="H")
    _maybe_lab(chart, "UA nitrite", collected, value="Positive", unit="", reference_range="Negative", flag="H")
    _maybe_vital(chart, "BP", "108/64 mmHg")
    _maybe_vital(chart, "Pulse", "96 bpm")
    _maybe_vital(chart, "Temp", "38.1 °C")
    _maybe_vital(chart, "SpO₂", "95%")
    _maybe_vital(chart, "Weight", "52 kg")


def _sofia(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20021", first="Sofia", last="Ramirez", preferred=None, dob="1988-04-04", sex="Female",
        pronouns="she/her", course=course, mode="practice", case_key="practice_shoulder", label="Practice: Shoulder rehab",
        cc="Right shoulder pain reaching overhead at work.",
        hpi="38-year-old female, 8 weeks of right lateral shoulder pain after stocking shelves. Pain 5/10, worse at night. Positive painful arc. No neck pain or numbness.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient", program="Plan of care active",
        family="Noncontributory.", surgical="None.",
        social="Grocery stocker, right-hand dominant. Yoga 1x/week.",
        encounter_type="PT visit #3",
        payer="UnitedHealthcare", member="UHC-55801", group="RETAIL-W",
        em_name="Luis Ramirez", em_phone="915-555-0155", em_rel="Spouse",
    )
    _fill_sofia(chart)
    return chart


def _fill_sofia(chart: Patient) -> None:
    _contacts(chart, payer="UnitedHealthcare", member="UHC-55801", group="RETAIL-W",
              em_name="Luis Ramirez", em_phone="915-555-0155", em_rel="Spouse")
    _maybe_med(chart, "Naproxen", dose="500 mg", route="PO", frequency="Twice daily", indication="Shoulder pain")
    _maybe_med(chart, "Cyclobenzaprine", dose="5 mg", route="PO", frequency="At bedtime as needed", indication="Muscle spasm")
    _maybe_problem(chart, "Unspecified rotator cuff tear or rupture of right shoulder, not specified as traumatic", code="M75.101")
    _maybe_vital(chart, "BP", "120/76 mmHg")
    _maybe_vital(chart, "Pulse", "72 bpm")
    _maybe_vital(chart, "Pain", "5/10")


def _deshawn(course: Course) -> Patient:
    chart = _patient(
        mrn="TR-20022", first="DeShawn", last="Carter", preferred=None, dob="1959-09-30", sex="Male",
        pronouns="he/him", course=course, mode="practice", case_key="practice_cva", label="Practice: Stroke rehab",
        cc="Gait and balance after left MCA stroke 10 weeks ago.",
        hpi="66-year-old male, 10 weeks post left MCA ischemic stroke. Uses a cane. Residual right hemiparesis. Goal is independent household ambulation. No new weakness.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient", program="Plan of care active",
        family="Brother: stroke at 70.", surgical="PEG removed (2026).",
        social="Retired bus driver. Lives with son. Former smoker.",
        encounter_type="Neuro PT visit #8",
        payer="Medicare", member="1EG4-DC8-WW02", group="MED-B",
        em_name="Andre Carter", em_phone="915-555-0199", em_rel="Son",
        code_status="DNR",
        advance_notes="Simulated DNR order on file after stroke; family aware.",
    )
    _fill_deshawn(chart)
    return chart


def _fill_deshawn(chart: Patient) -> None:
    _contacts(
        chart,
        payer="Medicare",
        member="1EG4-DC8-WW02",
        group="MED-B",
        em_name="Andre Carter",
        em_phone="915-555-0199",
        em_rel="Son",
        code_status="DNR",
        advance_notes="Simulated DNR order on file after stroke; family aware.",
    )
    chart.code_status = "DNR"
    chart.advance_directive_notes = chart.advance_directive_notes or (
        "Simulated DNR order on file after stroke; family aware."
    )
    _maybe_lung(chart, "RUL", "clear")
    _maybe_lung(chart, "RML", "clear")
    _maybe_lung(chart, "RLL", "diminished", "Right base quieter after stroke admission.")
    _maybe_lung(chart, "LUL", "clear")
    _maybe_lung(chart, "LLL", "clear")
    _maybe_allergy(chart, "NKDA")
    _maybe_med(chart, "Aspirin", dose="81 mg", route="PO", frequency="Once daily", indication="Stroke secondary prevention")
    _maybe_med(chart, "Clopidogrel", dose="75 mg", route="PO", frequency="Once daily", indication="Stroke secondary prevention")
    _maybe_med(chart, "Atorvastatin", dose="80 mg", route="PO", frequency="Once daily at bedtime", indication="ASCVD")
    _maybe_med(chart, "Lisinopril", dose="10 mg", route="PO", frequency="Once daily", indication="Hypertension")
    _maybe_med(chart, "Metformin", dose="500 mg", route="PO", frequency="Twice daily", indication="Type 2 diabetes")
    _maybe_problem(chart, "Hemiplegia and hemiparesis following cerebral infarction affecting right dominant side", code="I69.351", since="2026-07")
    _maybe_problem(chart, "Type 2 diabetes mellitus without complications", code="E11.9")
    _maybe_problem(chart, "Essential hypertension", code="I10")
    _maybe_vital(chart, "BP", "134/80 mmHg")
    _maybe_vital(chart, "Pulse", "76 bpm")
    _maybe_vital(chart, "SpO₂", "97%")
    _maybe_vital(chart, "Weight", "88 kg")


def _carmen(course: Course, owner: User) -> Patient:
    chart = _patient(
        mrn="TR-10112-CD", first="Carmen", last="Ortiz", preferred=None, dob="1944-04-12", sex="Female",
        pronouns="she/her", course=course, mode="assessment", case_key="case_inr", owner=owner,
        cc="Warfarin follow-up. Last INR was high.",
        hpi="81-year-old female on warfarin for atrial fibrillation. Recent extra leafy greens at a family dinner. No bleeding, bruising on the forearm.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Mother: AF.", surgical="Cataract surgery (2019).", social="Lives independently. Daughter fills the pillbox.",
        encounter_type="Anticoagulation visit",
        payer="Medicare", member="1EG4-CO1-AF81", group="MED-A",
        em_name="Isabel Ortiz", em_phone="915-555-0148", em_rel="Daughter",
    )
    _fill_carmen(chart)
    return chart


def _fill_carmen(chart: Patient) -> None:
    _contacts(chart, payer="Medicare", member="1EG4-CO1-AF81", group="MED-A",
              em_name="Isabel Ortiz", em_phone="915-555-0148", em_rel="Daughter")
    _maybe_allergy(chart, "Aspirin", "Stomach upset", "mild")
    _maybe_med(chart, "Warfarin", dose="5 mg", route="PO", frequency="Once daily", indication="Atrial fibrillation", adherence="No missed doses this week")
    _maybe_med(chart, "Metoprolol tartrate", dose="25 mg", route="PO", frequency="Twice daily", indication="Rate control")
    _maybe_med(chart, "Furosemide", dose="20 mg", route="PO", frequency="Once daily", indication="Edema")
    _maybe_med(chart, "Levothyroxine", dose="50 mcg", route="PO", frequency="Once daily", indication="Hypothyroidism")
    _maybe_problem(chart, "Unspecified atrial fibrillation", code="I48.91", since="2018")
    _maybe_problem(chart, "Long term (current) use of anticoagulants", code="Z79.01")
    _maybe_problem(chart, "Hypothyroidism", code="E03.9")
    _maybe_lab(chart, "INR", date(2026, 9, 23), value="4.8", unit="", reference_range="2.0–3.0", flag="H")
    _maybe_lab(chart, "Hemoglobin", date(2026, 9, 23), value="11.4", unit="g/dL", reference_range="12.0–16.0", flag="L")
    _maybe_vital(chart, "BP", "128/76 mmHg")
    _maybe_vital(chart, "Pulse", "82 bpm")
    _maybe_vital(chart, "Weight", "58 kg")


def _james(course: Course, owner: User) -> Patient:
    chart = _patient(
        mrn="TR-10140-DR", first="James", last="Whitaker", preferred="Jim", dob="1952-02-02", sex="Male",
        pronouns="he/him", course=course, mode="assessment", case_key="case_hf", owner=owner,
        cc="Heart-failure med review after a 4 lb weight gain.",
        hpi="74-year-old male with HFrEF. Gained 4 lb in 5 days. More orthopnea. Taking furosemide later in the day so he can run errands.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Father: MI at 68.", surgical="CABG (2015).", social="Retired mechanic. Wife cooks low-salt meals most days.",
        encounter_type="Heart failure clinic",
        payer="Medicare", member="1EG4-JW3-HF74", group="MED-B",
        em_name="Helen Whitaker", em_phone="915-555-0121", em_rel="Spouse",
    )
    _fill_james(chart)
    return chart


def _fill_james(chart: Patient) -> None:
    _contacts(chart, payer="Medicare", member="1EG4-JW3-HF74", group="MED-B",
              em_name="Helen Whitaker", em_phone="915-555-0121", em_rel="Spouse")
    _maybe_allergy(chart, "Lisinopril", "Cough", "moderate")
    _maybe_med(chart, "Furosemide", dose="40 mg", route="PO", frequency="Once daily", indication="Volume overload", adherence="Takes late morning")
    _maybe_med(chart, "Carvedilol", dose="12.5 mg", route="PO", frequency="Twice daily", indication="HFrEF")
    _maybe_med(chart, "Spironolactone", dose="25 mg", route="PO", frequency="Once daily", indication="HFrEF")
    _maybe_med(chart, "Sacubitril/valsartan", dose="49/51 mg", route="PO", frequency="Twice daily", indication="HFrEF")
    _maybe_med(chart, "Dapagliflozin", dose="10 mg", route="PO", frequency="Once daily", indication="HFrEF")
    _maybe_med(chart, "Atorvastatin", dose="40 mg", route="PO", frequency="Once daily at bedtime", indication="ASCVD")
    _maybe_problem(chart, "Chronic systolic (congestive) heart failure", code="I50.22", since="2015")
    _maybe_problem(chart, "Hyperlipidemia", code="E78.5")
    collected = date(2026, 9, 27)
    _maybe_lab(chart, "Potassium", collected, value="3.3", unit="mmol/L", reference_range="3.5–5.1", flag="L")
    _maybe_lab(chart, "Serum creatinine", collected, value="1.4", unit="mg/dL", reference_range="0.7–1.3", flag="H")
    _maybe_lab(chart, "BNP", collected, value="840", unit="pg/mL", reference_range="<100", flag="H")
    _maybe_lab(chart, "Sodium", collected, value="133", unit="mmol/L", reference_range="136–145", flag="L")
    _maybe_vital(chart, "BP", "110/68 mmHg")
    _maybe_vital(chart, "Pulse", "88 bpm")
    _maybe_vital(chart, "Weight", "92 kg")
    _maybe_vital(chart, "SpO₂", "94%")


def _linh(course: Course, owner: User) -> Patient:
    chart = _patient(
        mrn="TR-10088-LO", first="Linh", last="Nguyen", preferred=None, dob="1981-05-30", sex="Female",
        pronouns="she/her", course=course, mode="assessment", case_key="case_lbp", owner=owner,
        cc="Low back pain for 3 weeks after lifting boxes.",
        hpi="45-year-old female with low back pain radiating to the right buttock, worse with sitting. No numbness or bowel/bladder changes.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Noncontributory.", surgical="None.", social="Warehouse supervisor. Walks 3x/week.",
        encounter_type="PT evaluation",
        payer="Aetna", member="AE-10088", group="WH-ELP",
        em_name="Minh Nguyen", em_phone="915-555-0171", em_rel="Spouse",
    )
    _fill_linh(chart)
    return chart


def _fill_linh(chart: Patient) -> None:
    _contacts(chart, payer="Aetna", member="AE-10088", group="WH-ELP",
              em_name="Minh Nguyen", em_phone="915-555-0171", em_rel="Spouse")
    _maybe_allergy(chart, "Codeine", "Nausea", "mild")
    _maybe_med(chart, "Naproxen", dose="220 mg", route="PO", frequency="Twice daily", indication="Back pain")
    _maybe_med(chart, "Methocarbamol", dose="500 mg", route="PO", frequency="Three times daily as needed", indication="Spasm")
    _maybe_problem(chart, "Low back pain, unspecified", code="M54.50")
    _maybe_vital(chart, "BP", "118/74 mmHg")
    _maybe_vital(chart, "Pulse", "70 bpm")
    _maybe_vital(chart, "Pain", "6/10")
    _maybe_vital(chart, "Weight", "61 kg")


async def _more_demo(db, phar, daniel, clarissa, ana, gerardo, pharmacy, therapy) -> None:
    rosa = await db.scalar(select(Patient).where(Patient.mrn == "TR-20001"))
    if rosa is not None and not await db.scalar(select(Appointment.id).where(Appointment.patient_id == rosa.id)):
        db.add(Appointment(
            patient_id=rosa.id,
            when=datetime(2026, 10, 20, 15, 0, tzinfo=timezone.utc),
            kind="Blood pressure follow-up",
            with_whom="Pharmacy clinic",
        ))
        db.add(Referral(
            patient_id=rosa.id,
            to_discipline_id=therapy.id,
            reason="Ankle swelling on amlodipine. Please evaluate gait and edema.",
            urgency="routine",
            created_by_id=daniel.id,
        ))

    if await db.scalar(select(Patient.id).where(Patient.mrn == "TR-10021-DR")) is None:
        helen = _patient(
            mrn="TR-10021-DR", first="Helen", last="Cho", preferred=None, dob="1954-04-18", sex="Female",
            pronouns="she/her", course=phar, mode="assessment", case_key="case_hf", owner=daniel,
            cc="More short of breath when walking to the mailbox.",
            hpi="72-year-old female with heart failure. Weight up 4 pounds in a week. Taking furosemide most mornings. Ankles swollen by evening. No chest pain.",
            lifecycle="Active", encounter_status="In progress", care="Outpatient",
            family="Father: heart failure.", surgical="Hysterectomy (2008).", social="Lives with her daughter. No tobacco.",
            encounter_type="Office visit",
        )
        helen.allergies.append(Allergy(substance="Lisinopril", reaction="Cough", severity="mild"))
        helen.medications.extend([
            Medication(name="Furosemide", dose="20 mg", route="PO", frequency="Once daily", indication="Heart failure", adherence="Skips the dose when she has plans"),
            Medication(name="Carvedilol", dose="6.25 mg", route="PO", frequency="Twice daily", indication="Heart failure"),
        ])
        helen.problems.append(Problem(code="I50.22", description="Chronic systolic heart failure", since="2019"))
        helen.labs.append(LabResult(name="BNP", value="840", unit="pg/mL", reference_range="<100", flag="H", collected_at=date(2026, 10, 2)))
        helen.vitals.extend([
            Vital(label="BP", value="108/64 mmHg"), Vital(label="Pulse", value="92 bpm"),
            Vital(label="SpO₂", value="94%"), Vital(label="Weight", value="81 kg"),
        ])
        db.add(helen)
        await db.flush()
        db.add(ClinicalNote(
            patient_id=helen.id,
            encounter_id=helen.encounter.id,
            template_id="pharmacy_mtm",
            author_id=daniel.id,
            discipline_id=pharmacy.id,
            mode="assessment",
            status="draft",
            version=2,
            content={
                "reason": "Short of breath and a 4-pound weight gain.",
                "med_experience": "Takes furosemide in the morning. Skips it when she will be out of the house.",
            },
            diagnoses=[],
        ))

    if await db.scalar(select(Patient.id).where(Patient.mrn == "TR-10030-CD")) is None:
        oscar = _patient(
            mrn="TR-10030-CD", first="Oscar", last="Nguyen", preferred=None, dob="1961-08-09", sex="Male",
            pronouns="he/him", course=phar, mode="assessment", case_key="case_statin", owner=clarissa,
            cc="Here to talk about his cholesterol medicine.",
            hpi="64-year-old male with type 2 diabetes and an LDL of 148. Not on a statin. Says a neighbor told him statins ruin your muscles. No muscle pain now.",
            lifecycle="Active", encounter_status="Checked out", care="Outpatient",
            family="Mother: stroke at 68.", surgical="None.", social="Retired bus driver. Former smoker, quit 2015.",
            encounter_type="Office visit",
        )
        oscar.medications.append(Medication(name="Metformin", dose="1000 mg", route="PO", frequency="Twice daily", indication="Type 2 diabetes"))
        oscar.problems.extend([
            Problem(code="E11.9", description="Type 2 diabetes mellitus without complications", since="2014"),
            Problem(code="E78.5", description="Hyperlipidemia, unspecified", since="2024"),
        ])
        oscar.labs.append(LabResult(name="LDL cholesterol", value="148", unit="mg/dL", reference_range="<100", flag="H", collected_at=date(2026, 9, 28)))
        oscar.vitals.extend([Vital(label="BP", value="136/82 mmHg"), Vital(label="Pulse", value="74 bpm")])
        db.add(oscar)
        await db.flush()
        returned = ClinicalNote(
            patient_id=oscar.id,
            encounter_id=oscar.encounter.id,
            template_id="pharmacy_mtm",
            author_id=clarissa.id,
            discipline_id=pharmacy.id,
            mode="assessment",
            status="returned",
            version=3,
            content={
                "reason": "Cholesterol follow-up.",
                "recommendations": "Start a statin.",
                "rationale": "LDL is high.",
            },
            diagnoses=[{"code": "E78.5", "label": "Hyperlipidemia, unspecified"}],
            routed_to_id=gerardo.id,
            signed_at=datetime(2026, 10, 3, 18, 10, tzinfo=timezone.utc),
            created_at=datetime(2026, 10, 3, 17, 30, tzinfo=timezone.utc),
        )
        db.add(returned)
        await db.flush()
        db.add(NoteComment(
            note_id=returned.id,
            author_id=gerardo.id,
            body="Name the statin and dose, and say why a moderate-intensity statin fits this patient.",
            kind="returned",
            created_at=datetime(2026, 10, 4, 15, 0, tzinfo=timezone.utc),
        ))

    ana_chart = await db.scalar(select(Patient).where(Patient.mrn == "TR-10057-AR"))
    if ana_chart is not None and not await db.scalar(select(ClinicalNote.id).where(ClinicalNote.patient_id == ana_chart.id, ClinicalNote.archived.is_(False))):
        done = datetime(2026, 9, 30, 17, 5, tzinfo=timezone.utc)
        db.add(ClinicalNote(
            patient_id=ana_chart.id,
            encounter_id=ana_chart.encounter.id,
            template_id="pharmacy_mtm",
            author_id=ana.id,
            discipline_id=pharmacy.id,
            mode="assessment",
            status="cosigned",
            version=5,
            content={
                "reason": "Diabetes follow-up, home glucose 180–230.",
                "recommendations": "Increase metformin to 1000 mg twice daily. Recheck A1C in 3 months.",
                "rationale": "A1C 10.5% on metformin 500 mg daily, with missed doses. Renal function is fine.",
            },
            diagnoses=[{"code": "E11.65", "label": "Type 2 diabetes mellitus with hyperglycemia"}],
            routed_to_id=gerardo.id,
            signed_at=datetime(2026, 9, 30, 16, 40, tzinfo=timezone.utc),
            cosigned_at=done,
            cosigned_by_id=gerardo.id,
            updated_at=done,
        ))


def _t2dm(course: Course, owner: User, mrn: str) -> Patient:
    chart = _patient(
        mrn=mrn, first="Arturo", last="Escobedo", preferred=None, dob="1969-03-14", sex="Male", pronouns="he/him",
        course=course, mode="assessment", case_key="case_t2dm", owner=owner,
        cc='Diabetes follow-up. "My sugars have been running high."',
        hpi="57-year-old male with type 2 diabetes diagnosed 10 years ago, on metformin 500 mg daily. Reports home fasting readings of 180–230 mg/dL for the past 2 months. Occasionally misses the dose. Denies hypoglycemia. Reports increased thirst.",
        lifecycle="Active", encounter_status="In progress", care="Outpatient",
        family="Mother: type 2 diabetes. Father: hypertension.", surgical="Appendectomy (1990).",
        social="Married. Never smoker. Alcohol 2 drinks/week. No drug use. Takes a daily multivitamin.",
        encounter_type="Office visit",
        payer="Blue Cross", member="BC-10057", group="FAC-ELP",
        em_name="Elena Escobedo", em_phone="915-555-0100", em_rel="Spouse",
    )
    chart.insurance_notes = "Prior authorization required for empagliflozin; coverage is pending payer review."
    _fill_t2dm(chart)
    return chart


def _fill_t2dm(chart: Patient) -> None:
    _contacts(chart, payer="Blue Cross", member="BC-10057", group="FAC-ELP",
              em_name="Elena Escobedo", em_phone="915-555-0100", em_rel="Spouse")
    _maybe_allergy(chart, "Penicillin", "Hives", "moderate")
    _maybe_med(chart, "Metformin", dose="500 mg", route="PO", frequency="Once daily", indication="Type 2 diabetes", adherence="Misses ~2 doses/week")
    _maybe_med(chart, "Multivitamin", dose="1 tablet", route="PO", frequency="Once daily", indication="Supplement")
    for med in list(chart.medications):
        if med.name in {"Lisinopril", "Atorvastatin"}:
            chart.medications.remove(med)
    _maybe_problem(chart, "Type 2 diabetes mellitus with hyperglycemia", code="E11.65", since="2016")
    collected = date(2026, 9, 15)
    _maybe_lab(chart, "Hemoglobin A1C", collected, value="10.5", unit="%", reference_range="4.0–5.6", flag="H")
    _maybe_lab(chart, "Fasting glucose", collected, value="212", unit="mg/dL", reference_range="70–99", flag="H")
    _maybe_lab(chart, "Serum creatinine", collected, value="0.9", unit="mg/dL", reference_range="0.7–1.3")
    _maybe_lab(chart, "eGFR", collected, value="92", unit="mL/min/1.73m²", reference_range=">60")
    _maybe_lab(chart, "Potassium", collected, value="4.2", unit="mmol/L", reference_range="3.5–5.1")
    _maybe_lab(chart, "LDL cholesterol", collected, value="96", unit="mg/dL", reference_range="<100")
    _maybe_vital(chart, "BP", "138/86 mmHg")
    _maybe_vital(chart, "Pulse", "78 bpm")
    _maybe_vital(chart, "SpO₂", "98%")
    _maybe_vital(chart, "Weight", "98 kg")
    _maybe_vital(chart, "Height", "178 cm")
    _maybe_vital(chart, "BMI", "30.9")


def _maya(course: Course, author: User) -> Patient:
    chart = _patient(
        mrn="CASE-10001", first="Maya", last="Chen", preferred=None, dob="1998-03-14", sex="Female",
        pronouns="she/her", course=course, mode="case", case_key="case_dysuria",
        cc="Burning with urination for two days.",
        hpi="22-year-old woman with dysuria, frequency, and suprapubic discomfort. No fever, flank pain, or vaginal discharge. Drinks little water during lab days.",
        lifecycle="Active", encounter_status="Scheduled", care="Outpatient", program="Pharmacy",
        family="Mother: type 2 diabetes. Father: hypertension.",
        surgical="None.",
        social="Lives with a roommate. No tobacco. Occasional alcohol on weekends. Sexually active, no regular contraception discussion documented.",
        encounter_type="Office visit",
    )
    chart.past_medical_history = "Hypertension, diagnosed last year. No prior urinary tract infections documented."
    chart.created_by_id = author.id
    _fill_maya(chart)
    return chart


def _fill_maya(chart: Patient) -> None:
    _maybe_allergy(chart, "Sulfa drugs", "Rash", "moderate")
    _maybe_med(chart, "Lisinopril", dose="10 mg", route="PO", frequency="Once daily", indication="Hypertension", adherence="Takes most mornings")
    _maybe_problem(chart, "Essential hypertension", code="I10", since="2025")
    _maybe_lab(chart, "Urinalysis", date(2026, 10, 20), value="Leukocyte esterase positive", unit="", reference_range="Negative", flag=None)
    _maybe_vital(chart, "BP", "128/78")
    _maybe_vital(chart, "Temp", "98.6 F")
    _maybe_vital(chart, "Pulse", "82")


def _andre(course: Course, author: User) -> Patient:
    chart = _patient(
        mrn="CASE-10002", first="Andre", last="Brooks", preferred=None, dob="1995-11-02", sex="Male",
        pronouns="he/him", course=course, mode="case", case_key="case_lbp",
        cc="Low back pain after lifting a box.",
        hpi="30-year-old man with right-sided low back pain for five days, worse with sitting and bending. No saddle anesthesia, bowel or bladder changes, or fever.",
        lifecycle="Active", encounter_status="Scheduled", care="Outpatient", program="Physical therapy",
        family="Father: chronic back pain.",
        surgical="None.",
        social="Warehouse work, mostly standing and lifting. No tobacco. Plays recreational basketball.",
        encounter_type="PT evaluation",
    )
    chart.past_medical_history = "No chronic illness. One prior episode of low back pain two years ago that resolved with rest."
    chart.created_by_id = author.id
    # Fill from chart pulls the PT flowsheet (measures, treatment, goals) into the daily note.
    chart.prefill_sections = ["chief_complaint", "vitals", "therapy", "diagnoses"]
    _fill_andre(chart)
    return chart


def _fill_andre(chart: Patient) -> None:
    _maybe_med(chart, "Ibuprofen", dose="400 mg", route="PO", frequency="Every 8 hours as needed", indication="Back pain", adherence="Takes with food")
    _maybe_problem(chart, "Low back pain", code="M54.50", since="This week")
    _maybe_vital(chart, "Pain", "6/10")
    _maybe_vital(chart, "BP", "118/74")


def _gloria(course: Course, author: User) -> Patient:
    chart = _patient(
        mrn="CASE-10003", first="Gloria", last="Ramos", preferred=None, dob="1961-05-23", sex="Female",
        pronouns="she/her", course=course, mode="case", case_key="case_hypoglycemia",
        cc="Shaky and sweaty before lunch for the past week.",
        hpi="65-year-old woman with type 2 diabetes. Her glipizide was raised from 5 mg to 10 mg twice daily two weeks ago. Since then she has had three episodes of shakiness, sweating, and confusion before lunch, with home readings of 52 to 61 mg/dL. She has been skipping breakfast to lose weight. No loss of consciousness.",
        lifecycle="Active", encounter_status="Scheduled", care="Outpatient", program="Pharmacy",
        family="Mother: type 2 diabetes. Sister: hypertension.",
        surgical="Cholecystectomy (2012).",
        social="Retired school cafeteria manager. Lives with her husband. No tobacco or alcohol.",
        encounter_type="Office visit",
        payer="Medicare Part D", member="MCR-55120", group="PDP-ELP",
        em_name="Ruben Ramos", em_phone="915-555-0143", em_rel="Spouse",
    )
    chart.past_medical_history = "Type 2 diabetes for 12 years. Hypertension. Stage 3a chronic kidney disease."
    chart.created_by_id = author.id
    _fill_gloria(chart)
    return chart


def _fill_gloria(chart: Patient) -> None:
    _maybe_allergy(chart, "Penicillin", "Hives", "moderate")
    _maybe_med(chart, "Glipizide", dose="10 mg", route="PO", frequency="Twice daily", indication="Type 2 diabetes", adherence="Takes it even when she skips breakfast")
    _maybe_med(chart, "Metformin", dose="500 mg", route="PO", frequency="Twice daily", indication="Type 2 diabetes")
    _maybe_med(chart, "Losartan", dose="50 mg", route="PO", frequency="Once daily", indication="Hypertension")
    _maybe_problem(chart, "Type 2 diabetes mellitus with hypoglycemia without coma", code="E11.649", since="2014")
    _maybe_problem(chart, "Essential hypertension", code="I10", since="2016")
    _maybe_problem(chart, "Chronic kidney disease, stage 3a", code="N18.31", since="2023")
    _maybe_lab(chart, "Hemoglobin A1C", date(2026, 11, 2), value="6.4", unit="%", reference_range="4.0–5.6", flag="H")
    _maybe_lab(chart, "eGFR", date(2026, 11, 2), value="52", unit="mL/min/1.73m²", reference_range=">60", flag="L")
    _maybe_lab(chart, "Fingerstick glucose", date(2026, 11, 30), value="58", unit="mg/dL", reference_range="70–99", flag="L")


def _gloria_key() -> dict:
    return {
        "diagnoses": [
            {
                "rank": 1,
                "code": "E11.649",
                "label": "Type 2 diabetes mellitus with hypoglycemia without coma",
                "rationale": "Repeated readings in the 50s with symptoms began after the glipizide dose was doubled.",
            },
            {
                "rank": 2,
                "code": "N18.31",
                "label": "Chronic kidney disease, stage 3a",
                "rationale": "Reduced kidney function raises the risk of sulfonylurea hypoglycemia.",
            },
        ],
        "plan_points": [
            "Reduce or stop glipizide and explain why.",
            "Teach the rule of 15 for treating a low reading.",
            "Ask her to eat breakfast on days she takes the morning dose.",
        ],
        "rationale": "Expected pharmacy workup for sulfonylurea hypoglycemia in an older adult with CKD.",
    }


# Simulation patients run through the clinic flow (waiting room, check-in, rooming).
# Homework charts (assessment and practice) never use those visit statuses.
SIM_DEMO = (
    # mrn, case master, nurse email, visit status, room
    ("SIM-1001", "CASE-10003", "daniel.reyes@miners.utep.edu", "Checked in", None),
    ("SIM-1002", "CASE-10001", "sam.torres@miners.utep.edu", "Roomed", "Exam 2"),
    ("SIM-1003", "CASE-10002", "luis.ortega@miners.utep.edu", "Scheduled", None),
    # Clarissa's brand-new simulation (nurse station): scheduled, nothing started yet.
    ("SIM-1004", "CASE-10001", "clarissa.dominguez@miners.utep.edu", "Scheduled", None),
    # A finished visit waiting for the instructor: vitals in, visit note signed and submitted.
    ("SIM-1005", "CASE-10003", "ana.rios@miners.utep.edu", "In progress", "Exam 1"),
)
SIM_FOR_REVIEW = "SIM-1005"
PRE_VISIT = {"Scheduled", "Checked in", "Roomed", "Waiting"}


async def _simulations(db, instructor: User) -> None:
    from app.models.clinical import current_encounter
    from app.services.charts import mirror_visit
    from app.services.simulation import start_simulation

    for mrn, case_mrn, nurse_email, status, room in SIM_DEMO:
        if await db.scalar(select(Patient.id).where(Patient.mrn == mrn)) is not None:
            continue
        source = await db.scalar(select(Patient).where(Patient.mrn == case_mrn, Patient.mode == "case"))
        nurse = await _user_by_email(db, nurse_email)
        if source is None or nurse is None:
            continue
        await db.refresh(source, attribute_names=list(_CHART_TREE))
        clone = await start_simulation(
            db, source=source, actor=instructor, role="instructor", course_id=source.course_id,
            nurse_id=nurse.id, pharmacist_id=None, provider_id=None, ip=None,
        )
        clone.mrn = mrn
        visit = current_encounter(clone)
        if visit is not None:
            visit.status = status
            visit.room = room
            mirror_visit(clone, visit)
        else:
            clone.encounter_status = status
            clone.room = room
        await db.flush()
    await _sim_note_for_review(db, instructor)


async def _sim_note_for_review(db, instructor: User) -> None:
    """Give the instructor's Simulation page one submitted visit note to review."""
    chart = await db.scalar(select(Patient).where(Patient.mrn == SIM_FOR_REVIEW, Patient.mode == "simulation"))
    nurse = await _user_by_email(db, "ana.rios@miners.utep.edu")
    pharmacy = await db.scalar(select(Discipline).where(Discipline.code == "pharmacy"))
    if chart is None or nurse is None or pharmacy is None:
        return
    if await db.scalar(select(ClinicalNote.id).where(ClinicalNote.patient_id == chart.id)) is not None:
        return
    from app.models.clinical import current_encounter

    await db.refresh(chart, attribute_names=["encounters", "vitals"])
    visit = current_encounter(chart)
    chart.vitals.append(Vital(label="BP", value="104/66 mmHg"))
    chart.simulation_phase = "ready"
    signed = datetime.now(timezone.utc)
    db.add(ClinicalNote(
        patient_id=chart.id,
        encounter_id=visit.id if visit else None,
        template_id="pharmacy_mtm",
        author_id=nurse.id,
        discipline_id=pharmacy.id,
        mode="simulation",
        kind="visit",
        status="pending_review",
        version=3,
        routed_to_id=instructor.id,
        signed_at=signed,
        body_locked=True,
        content={
            "reason": "Shaky and sweaty before lunch for the past week.",
            "med_experience": "Glipizide was raised to 10 mg twice daily two weeks ago. Skips breakfast most days.",
            "objective": "BP 104/66 mmHg. Home glucose 52 to 61 mg/dL before lunch. Stage 3a CKD.",
            "dtp": "Safety: hypoglycemia from a sulfonylurea dose increase with skipped meals and reduced kidney function.",
            "recommendations": "1. Reduce glipizide to 5 mg twice daily.\n2. Eat breakfast on days she takes the morning dose.",
            "monitoring": "Glucose log before meals for 1 week. Call for any reading under 70 mg/dL.",
            "education": "Taught the rule of 15 for treating a low reading.",
            "followup": "Pharmacy clinic in 1 week with the glucose log.",
        },
        diagnoses=[{"code": "E11.649", "label": "Type 2 diabetes mellitus with hypoglycemia without coma"}],
    ))
    await db.flush()


# Clarissa Dominguez (student, PHAR 5320): two finished, graded assignments.
CLARISSA = "clarissa.dominguez@miners.utep.edu"
CLARISSA_DONE = (
    {
        "mrn": "TR-10112-CD",
        "content": {
            "reason": "Warfarin follow-up. INR 4.8 at today's check, goal 2.0–3.0.",
            "med_experience": "Warfarin 5 mg every evening from a pillbox her daughter fills. No missed or extra doses. Ate a large serving of greens at a family dinner last weekend, then none since.",
            "objective": "INR 4.8 (H), hemoglobin 11.4 g/dL (L, stable from 11.6). BP 128/76, pulse 82. Small forearm bruise, no other bleeding. Meds: warfarin, metoprolol tartrate, furosemide, levothyroxine. Allergy: aspirin (stomach upset).",
            "dtp": "Safety: supratherapeutic INR without bleeding. Contributing factor: inconsistent vitamin K intake.",
            "rationale": "INR between 4.5 and 10 with no bleeding: hold one dose and resume at a lower weekly dose. Vitamin K is not needed without bleeding.",
            "recommendations": "1. Hold tonight's warfarin dose.\n2. Resume at 5 mg daily except 2.5 mg on Mondays and Fridays (30 mg/week, 14% lower).\n3. No change to other medicines.",
            "monitoring": "Recheck INR in 5 days. Watch for dark stools, nosebleeds, or new bruising.",
            "education": "Keep leafy greens steady week to week instead of avoiding them. Taught bleeding warning signs and when to call. Daughter updated the pillbox with the new schedule.",
            "followup": "Anticoagulation clinic in 5 days for INR.",
        },
        "diagnoses": [
            {"code": "R79.1", "label": "Abnormal coagulation profile"},
            {"code": "Z79.01", "label": "Long term (current) use of anticoagulants"},
        ],
        "signed": datetime(2026, 9, 24, 10, 15, tzinfo=timezone.utc),
        "cosigned": datetime(2026, 9, 25, 8, 40, tzinfo=timezone.utc),
        "scores": [
            ("s", 19, "Clear diet history that explains the high INR."),
            ("o", 18, "Good. Trend the hemoglobin against the prior value in the note itself."),
            ("a", 19, "Correct priority and a clear link to the vitamin K change."),
            ("p", 18, "Dose change is right. Write the weekly total next to the daily schedule."),
            ("safety", 20, "Allergy and bleeding check documented."),
        ],
        "overall": "Strong revision. Your hold-and-reduce plan matches the guideline, and the patient teaching was specific.",
        "cosign_comment": "Co-signed. Good revision. The plan is specific and safe.",
    },
    {
        "mrn": "TR-10030-CD",
        "content": {
            "reason": "Cholesterol follow-up. LDL 148 mg/dL and not on a statin.",
            "med_experience": "Metformin 1000 mg twice daily, no missed doses. Declined a statin last year because a neighbor said statins ruin your muscles. No muscle pain now.",
            "objective": "LDL 148 mg/dL (H, goal <100). BP 136/82, pulse 74. Type 2 diabetes since 2014. Former smoker, quit 2015. Mother had a stroke at 68.",
            "dtp": "Indication: needs a statin for diabetes and age 40–75. Adherence risk: worry about muscle side effects.",
            "rationale": "Diabetes at age 64 calls for at least a moderate-intensity statin. His family history and former smoking push toward high intensity, but he is worried about side effects, so start moderate and step up.",
            "recommendations": "1. Start atorvastatin 20 mg once daily in the evening.\n2. Raise to 40 mg at the 6-week visit if he tolerates it and LDL is still above goal.",
            "monitoring": "Fasting lipids in 6 weeks. Ask about muscle aches at every visit.",
            "education": "True muscle problems are uncommon. Call if he has unexplained muscle pain or dark urine. Explained the stroke and heart attack risk reduction in plain terms.",
            "followup": "Pharmacy clinic in 6 weeks with lipid results.",
        },
        "diagnoses": [
            {"code": "E78.5", "label": "Hyperlipidemia, unspecified"},
            {"code": "E11.9", "label": "Type 2 diabetes mellitus without complications"},
        ],
        "signed": datetime(2026, 10, 5, 14, 30, tzinfo=timezone.utc),
        "cosigned": datetime(2026, 10, 6, 9, 10, tzinfo=timezone.utc),
        "scores": [
            ("s", 17, "Good capture of his statin concern. Add how many years he has had diabetes to the subjective."),
            ("o", 17, "List his current medicines with doses in the objective."),
            ("a", 18, "Correct indication and intensity reasoning."),
            ("p", 17, "Good titration plan. Name the LDL goal in the plan, not only the labs."),
            ("safety", 19, "Side-effect counseling was clear."),
        ],
        "overall": "Solid note. The intensity choice is well reasoned. Tighten the objective section next time.",
        "cosign_comment": "Co-signed. Nice job addressing his statin worries.",
    },
)
# Clarissa's second course (PHYT 6310, Clinical Practice I): two graded PT daily notes.
CLARISSA_PT = (
    {
        "mrn": "TR-63001-CD", "first": "Teresa", "last": "Molina", "dob": "1968-03-11", "sex": "Female",
        "cc": "Three weeks after a right total knee replacement. Stiff in the mornings, using a cane outside.",
        "med": ("Acetaminophen", "500 mg", "PO", "Every 6 hours as needed", "Knee pain after surgery"),
        "problem": ("Presence of right artificial knee joint", "Z96.651"),
        "allergy": ("Codeine", "Nausea", "mild"),
        "vitals": ("128/78 mmHg", "76 bpm"),
        "template": "pt_daily_soap", "discipline": "physical_therapy",
        "content": {
            "visit_number": "4",
            "subjective": "Pain 4/10 at rest, 6/10 on stairs (was 7/10 last week). Stiff for about 30 minutes each morning. Doing her home exercises twice a day. Wants to walk her granddaughter to school without the cane.",
            "measures": "R knee AROM 5 to 98 degrees (last visit 10 to 90). Quad lag 5 degrees on straight leg raise. Gait: cane in left hand, reduced R knee flexion in swing, 10 m walk 0.82 m/s. Incision healed, mild swelling, no calf tenderness or redness.",
            "interventions": "Stationary bike 8 min for range of motion. Patellar mobilization and R knee flexion/extension mobilization 10 min. Quad sets, short arc quads, heel slides 3x10. Step-ups on a 4 inch step 2x10 with rail. Gait training without the cane indoors 5 min, contact guard. Ice 10 min at the end.",
            "progress": "Gained 13 degrees of total motion this week and stair pain is down. On track for the 4-week goal of 0 to 110 degrees. Still needs skilled care for quad strength and gait.",
            "plan": "Continue 3 times a week. Progress step height and start wall sits next visit. Wean the cane indoors this week. HEP updated with prone hangs for extension. Call the surgeon if swelling, redness or calf pain increases.",
        },
        "diagnoses": [
            {"code": "Z96.651", "label": "Presence of right artificial knee joint"},
            {"code": "M25.661", "label": "Stiffness of right knee"},
        ],
        "signed": datetime(2026, 10, 8, 17, 20, tzinfo=timezone.utc),
        "cosigned": datetime(2026, 10, 9, 8, 50, tzinfo=timezone.utc),
        "scores": [
            ("subjective", 19, "Good pain trend and a functional goal in her own words."),
            ("objective", 18, "Strong measures. Add the assistance level for the step-ups."),
            ("assessment", 19, "Clear link between the gains and the goals, and the skilled need is stated."),
            ("plan", 18, "Good progression. Give a target date for weaning the cane outdoors."),
            ("safety", 19, "DVT screen and when to call the surgeon are documented."),
        ],
        "overall": "Excellent daily note. Measurable, goal-directed and safe. Keep writing the assistance level for every activity.",
        "cosign_comment": "Co-signed. Very good post-op documentation.",
    },
    {
        "mrn": "TR-63002-CD", "first": "Ruben", "last": "Castillo", "dob": "1985-07-22", "sex": "Male",
        "cc": "Right shoulder pain when he reaches overhead at work. Third visit.",
        "med": ("Naproxen", "220 mg", "PO", "Twice daily as needed", "Shoulder pain"),
        "problem": ("Impingement syndrome of right shoulder", "M75.41"),
        "allergy": None,
        "vitals": ("124/80 mmHg", "72 bpm"),
        "template": "pt_daily_soap", "discipline": "physical_therapy",
        "content": {
            "visit_number": "3",
            "subjective": "Pain 3/10 at rest, 5/10 reaching to the top shelf at the warehouse (was 6/10). Sleeping on his right side again two nights this week. Did the band exercises most days.",
            "measures": "R shoulder flexion 160 degrees, abduction 150 degrees with a painful arc from 90 to 120. Hawkins-Kennedy positive. ER strength 4/5, scaption 4-/5. Posture: rounded shoulders.",
            "interventions": "Posterior capsule stretch and thoracic extension over a foam roll 10 min. Scapular retraction and band external rotation 3x12. Scaption to 90 degrees with 1 lb 2x10. Reviewed lifting with the load close to his body.",
            "progress": "Pain with reaching is improving and sleep is better. Strength still limits overhead work.",
            "plan": "Continue twice a week for 4 weeks. Add prone Y and T next visit. HEP: band ER and retraction daily.",
        },
        "diagnoses": [{"code": "M75.41", "label": "Impingement syndrome of right shoulder"}],
        "signed": datetime(2026, 10, 21, 16, 10, tzinfo=timezone.utc),
        "cosigned": datetime(2026, 10, 22, 9, 25, tzinfo=timezone.utc),
        "scores": [
            ("subjective", 17, "Good work-related detail. Add how long he can work overhead before pain starts."),
            ("objective", 17, "Measures are solid. Note sets, reps and resistance for every exercise."),
            ("assessment", 18, "Reasonable interpretation. Tie it back to his return-to-work goal."),
            ("plan", 16, "Add measurable goals with dates (ROM, strength, pain at work)."),
            ("safety", 18, "Good body mechanics teaching. Document that you screened for neck involvement."),
        ],
        "overall": "Good note with useful measures. Next time, write measurable goals with dates in the plan.",
        "cosign_comment": "Co-signed. Add measurable goals going forward.",
    },
)
# Notes older than this came from earlier seeds. Newer ones are real demo work and are never touched.
SEED_CUTOFF = datetime(2026, 11, 1, tzinfo=timezone.utc)
CLARISSA_RETIRED = ("TR-CASE-MAYA-CD", "TR-10057-CD")

# Practice charts kept for the demo: four pharmacy (Rosa, Elena, Hector, Priya) and two PT
# (Marcus, Sofia). These others are hidden (soft-deleted, not removed) to cut clutter.
RETIRED_PRACTICE = (
    "TR-20006", "TR-20007", "TR-20008", "TR-20009", "TR-20022",
    "TR-X-PADILLA", "TR-X-LUNA", "TR-X-RIVERA", "TR-X-MORALES", "TR-X-HERNANDEZ",
    "TR-X-AGUILAR", "TR-X-FUENTES", "TR-X-PATEL",
)


# Assigned charts of the extra roster students. Their notes are one-line filler that crowd
# the instructor review queue, so the charts are hidden (soft-deleted, not removed). The
# students stay on the roster for sim lab check-in.
RETIRED_FILLER = (
    "TR-X-WALKER", "TR-X-BAKER", "TR-X-ROMERO", "TR-X-KIM", "TR-X-TRAN", "TR-X-MILLER",
    "TR-X-ACOSTA", "TR-X-JOHANSEN", "TR-X-DIAZ", "TR-X-SALAZAR", "TR-X-VEGA", "TR-X-CRUZ",
    "TR-X-DELGADO", "TR-X-JACKSON", "TR-X-COLLINS", "TR-X-WRIGHT", "TR-X-LIU", "TR-X-PRICE",
    "TR-X-NELSON", "TR-X-GALLEGOS", "TR-X-IBARRA", "TR-X-ORTIZ", "TR-X-SOTO", "TR-X-CHAVEZ",
)


# Extra assigned copies that repeated a patient already on the instructor's lists (Ana's
# Maya Chen copy sat next to the Maya Chen case and the Maya Chen simulation). Hidden, not removed.
RETIRED_ASSIGNED = ("TR-CASE-MAYA-AR",)
# PHAR 5101 has no cases yet, so Joe's seat there only showed empty pages in the demo. The
# seat is marked inactive (not deleted); clear deactivated_at to bring it back.
DEMO_INACTIVE_SEATS = (("joe.mota@utep.edu", "PHAR 5101"),)


# Databases seeded before the demo cleanup still carry placeholder names. Startup renames
# them in place so the live site matches a fresh seed without a reset.
LEGACY_STUDENTS = {
    "peter.parker@miners.utep.edu": ("mateo.flores@miners.utep.edu", "Mateo", "Flores"),
    "wanda.maximoff@miners.utep.edu": ("sofia.herrera@miners.utep.edu", "Sofia", "Herrera"),
    "stephen.strange@miners.utep.edu": ("adrian.medina@miners.utep.edu", "Adrian", "Medina"),
    "scott.lang@miners.utep.edu": ("noah.garcia@miners.utep.edu", "Noah", "Garcia"),
    "bucky.barnes@miners.utep.edu": ("carlos.mendoza@miners.utep.edu", "Carlos", "Mendoza"),
    "jessica.jones@miners.utep.edu": ("emily.navarro@miners.utep.edu", "Emily", "Navarro"),
    "matt.murdock@miners.utep.edu": ("jacob.salinas@miners.utep.edu", "Jacob", "Salinas"),
}
# Old MRNs of charts that the cleanup hides (practice clutter and filler assignments).
LEGACY_RETIRED = (
    "TR-M-STARK", "TR-M-POTTS", "TR-M-HOGAN", "TR-M-DANVERS", "TR-M-KHAN",
    "TR-M-FURY", "TR-M-MAY", "TR-M-PIETRO", "TR-M-VISION", "TR-M-WONG", "TR-M-PALMER",
    "TR-M-LEWIS", "TR-M-SELVIG", "TR-M-HOPE", "TR-M-WILSON", "TR-M-BISHOP", "TR-M-KNIGHT",
    "TR-M-WING", "TR-M-PAGE", "TR-M-NELSON", "TR-M-CHAVEZ",
)
PRACTICE_LABELS = {
    "TR-20001": "Practice: Hypertension",
    "TR-20002": "Practice: Knee rehab",
    "TR-20003": "Practice: Anticoagulation",
    "TR-20004": "Practice: COPD",
    "TR-20005": "Practice: Thyroid",
    "TR-20021": "Practice: Shoulder rehab",
}


async def _legacy_cleanup(db) -> None:
    for old_email, (new_email, first, last) in LEGACY_STUDENTS.items():
        user = await _user_by_email(db, old_email)
        if user is None or await _user_by_email(db, new_email) is not None:
            continue
        user.email, user.first_name, user.last_name = new_email, first, last
    for chart in (await db.scalars(select(Patient).where(Patient.last_name == "Einstein", Patient.mrn.like("TR-10057-%")))).all():
        chart.first_name, chart.last_name = "Arturo", "Escobedo"
        if chart.emergency_contact_name == "Elsa Einstein":
            chart.emergency_contact_name = "Elena Escobedo"
    for mrn, label in PRACTICE_LABELS.items():
        chart = await db.scalar(select(Patient).where(Patient.mrn == mrn, Patient.mode == "practice"))
        if chart is not None and (chart.practice_label or "").startswith("Test Patient"):
            chart.practice_label = label
    homework = (await db.scalars(
        select(Patient).options(selectinload(Patient.encounters)).where(
            Patient.mode.in_(["assessment", "practice"]), Patient.encounter_status.in_(PRE_VISIT),
        )
    )).all()
    for chart in homework:
        chart.encounter_status = "In progress"
        for visit in chart.encounters:
            if visit.closed_at is None and visit.status in PRE_VISIT:
                visit.status = "In progress"
    await db.flush()


async def _retire_clutter(db) -> None:
    when = datetime.now(timezone.utc)
    for mrns, modes in (
        (RETIRED_PRACTICE, ("practice",)),
        (RETIRED_FILLER, ("assessment",)),
        (RETIRED_ASSIGNED, ("assessment",)),
        (LEGACY_RETIRED, ("practice", "assessment")),
    ):
        rows = (await db.scalars(
            select(Patient).where(Patient.mrn.in_(mrns), Patient.mode.in_(modes), Patient.deleted_at.is_(None))
        )).all()
        for row in rows:
            row.deleted_at = when
    for email, code in DEMO_INACTIVE_SEATS:
        seats = (await db.scalars(
            select(CourseMembership)
            .join(User, User.id == CourseMembership.user_id)
            .join(Course, Course.id == CourseMembership.course_id)
            .join(Role, Role.id == CourseMembership.role_id)
            .where(User.email == email, Course.code == code, Role.code == "instructor", CourseMembership.deactivated_at.is_(None))
        )).all()
        for seat in seats:
            seat.deactivated_at = when
    await db.flush()


# The demo shows one practice case in the pharmacy course (Rosa Villalobos), next to each
# student's assigned cases. The other pharmacy practice charts stay in the database for
# tests and can be restored by clearing deleted_at.
DEMO_HIDDEN_PRACTICE = ("TR-20003", "TR-20004", "TR-20005")
# One unclear dose on the practice case, so the Dose flags tile has something real to show.
DEMO_FLAGGED_MED = {
    "name": "Potassium chloride ER", "dose": "10", "route": "PO", "frequency": "Once daily",
    "indication": "Low potassium on hydrochlorothiazide", "adherence": "Bottle label says 10, no unit written",
}


async def _demo_practice(db) -> None:
    """Hide the extra pharmacy practice charts and plant one dose flag on Rosa's chart."""
    from app.services.dose_check import check_dose

    when = datetime.now(timezone.utc)
    for row in (await db.scalars(
        select(Patient).where(
            Patient.mrn.in_(DEMO_HIDDEN_PRACTICE), Patient.mode == "practice", Patient.deleted_at.is_(None)
        )
    )).all():
        row.deleted_at = when
    rosa = await db.scalar(
        select(Patient).where(Patient.mrn == "TR-20001", Patient.mode == "practice", Patient.deleted_at.is_(None))
        .options(selectinload(Patient.medications))
    )
    if rosa is not None and not any(med.name == DEMO_FLAGGED_MED["name"] for med in rosa.medications):
        rosa.medications.append(Medication(
            **DEMO_FLAGGED_MED, flags=check_dose(DEMO_FLAGGED_MED["dose"], DEMO_FLAGGED_MED["name"]),
        ))
    await db.flush()


async def _clarissa_pt_charts(db) -> None:
    """Enroll Clarissa in PHYT 6310 and give her two PT charts (graded by _clarissa_work)."""
    clarissa = await _user_by_email(db, CLARISSA)
    pt = await db.scalar(select(Course).where(Course.code == "PHYT 6310").order_by(Course.term.desc()))
    therapy = await db.scalar(select(Discipline).where(Discipline.code == "physical_therapy"))
    student = await db.scalar(select(Role).where(Role.code == "student"))
    if not all([clarissa, pt, therapy, student]):
        return
    await _member(db, clarissa, pt, student, therapy)
    for item in CLARISSA_PT:
        found = await db.scalar(select(Patient.id).where(Patient.mrn == item["mrn"]))
        if found is not None:
            continue
        row = await _ensure_chart(db, item["mrn"], lambda item=item: _patient(
            mrn=item["mrn"], first=item["first"], last=item["last"], dob=item["dob"], sex=item["sex"],
            pronouns="she/her" if item["sex"] == "Female" else "he/him",
            course=pt, mode="assessment", case_key=item["mrn"].lower(), owner=clarissa,
            cc=item["cc"], hpi=item["cc"], lifecycle="Active", encounter_status="In progress",
            care="Outpatient", family="Noncontributory.", surgical="None.",
            social="Lives in El Paso. No tobacco.", encounter_type="PT evaluation",
        ))
        await db.refresh(row, attribute_names=list(_CHART_TREE))
        name, dose, route, frequency, indication = item["med"]
        _maybe_med(row, name, dose=dose, route=route, frequency=frequency, indication=indication)
        _maybe_problem(row, item["problem"][0], code=item["problem"][1], since="2026")
        if item["allergy"]:
            _maybe_allergy(row, *item["allergy"])
        _maybe_vital(row, "BP", item["vitals"][0])
        _maybe_vital(row, "Pulse", item["vitals"][1])
    await db.flush()


# One more open (not started) pharmacy assignment for Clarissa, next to the Gloria Ramos case.
CLARISSA_OPEN = {
    "mrn": "TR-10071-CD", "first": "Jorge", "last": "Medina", "dob": "1967-02-19", "sex": "Male",
    "cc": "Blood pressure still in the 150s at home on lisinopril. Here for a medication review.",
    "med": ("Lisinopril", "20 mg", "PO", "Once daily", "Hypertension"),
    "problem": ("Essential hypertension", "I10"),
    "vitals": ("152/94 mmHg", "78 bpm"),
}


async def _clarissa_open_case(db) -> None:
    clarissa = await _user_by_email(db, CLARISSA)
    phar = await db.scalar(select(Course).where(Course.code == "PHAR 5320").order_by(Course.term.desc()))
    item = CLARISSA_OPEN
    if clarissa is None or phar is None:
        return
    if await db.scalar(select(Patient.id).where(Patient.mrn == item["mrn"])) is not None:
        return
    row = await _ensure_chart(db, item["mrn"], lambda: _patient(
        mrn=item["mrn"], first=item["first"], last=item["last"], dob=item["dob"], sex=item["sex"],
        pronouns="he/him", course=phar, mode="assessment", case_key=item["mrn"].lower(), owner=clarissa,
        cc=item["cc"], hpi=item["cc"], lifecycle="Active", encounter_status="In progress",
        care="Outpatient", family="Father had a stroke at 70.", surgical="None.",
        social="Lives in El Paso with his wife. No tobacco.", encounter_type="Office visit",
    ))
    await db.refresh(row, attribute_names=list(_CHART_TREE))
    name, dose, route, frequency, indication = item["med"]
    _maybe_med(row, name, dose=dose, route=route, frequency=frequency, indication=indication)
    _maybe_problem(row, item["problem"][0], code=item["problem"][1], since="2019")
    _maybe_vital(row, "BP", item["vitals"][0])
    _maybe_vital(row, "Pulse", item["vitals"][1])
    await db.flush()


async def _clarissa_work(db, reviewer: User) -> None:
    clarissa = await _user_by_email(db, CLARISSA)
    pharmacy = await db.scalar(select(Discipline).where(Discipline.code == "pharmacy"))
    if clarissa is None or pharmacy is None:
        return
    for item in (*CLARISSA_DONE, *CLARISSA_PT):
        chart = await db.scalar(select(Patient).where(Patient.mrn == item["mrn"], Patient.owner_id == clarissa.id))
        if chart is None:
            continue
        await db.refresh(chart, attribute_names=["encounters"])
        mine = (await db.scalars(
            select(ClinicalNote).where(
                ClinicalNote.patient_id == chart.id,
                ClinicalNote.author_id == clarissa.id,
                ClinicalNote.archived.is_(False),
            ).order_by(ClinicalNote.created_at)
        )).all()
        if any(row.status == "cosigned" for row in mine):
            continue  # already finished; leave anything newer alone
        note = next((row for row in reversed(mine) if row.status != "draft"), None)
        for row in mine:
            if row is not note and (row.created_at is None or row.created_at < SEED_CUTOFF):
                row.archived = True
        if note is None:
            discipline = pharmacy
            if item.get("discipline", "pharmacy") != "pharmacy":
                discipline = await db.scalar(select(Discipline).where(Discipline.code == item["discipline"]))
            note = ClinicalNote(
                patient_id=chart.id, encounter_id=chart.encounter.id, template_id=item.get("template", "pharmacy_mtm"),
                author_id=clarissa.id, discipline_id=discipline.id, mode="assessment",
                created_at=item["signed"],
            )
            db.add(note)
        note.status = "cosigned"
        note.version = max(note.version or 1, 4)
        note.content = item["content"]
        note.diagnoses = item["diagnoses"]
        note.routed_to_id = reviewer.id
        note.signed_at = item["signed"]
        note.cosigned_at = item["cosigned"]
        note.cosigned_by_id = reviewer.id
        note.body_locked = True
        note.updated_at = item["cosigned"]
        note.rubric_scores = {
            "criteria": [
                {"id": cid, "score": score, "max_points": 20, "feedback": feedback}
                for cid, score, feedback in item["scores"]
            ],
            "overall_feedback": item["overall"],
        }
        await db.flush()
        await _ensure_comment(db, note, reviewer, "cosigned", item["cosign_comment"])
        chart.encounter_status = "Checked out"
        for visit in chart.encounters:
            if visit.closed_at is None:
                visit.status = "Checked out"
                visit.closed_at = item["cosigned"]
    for mrn in CLARISSA_RETIRED:
        extra = await db.scalar(select(Patient).where(Patient.mrn == mrn, Patient.owner_id == clarissa.id))
        if extra is not None and extra.deleted_at is None:
            extra.deleted_at = datetime.now(timezone.utc)
    await db.flush()


async def _ensure_cases(db, phar: Course, pt: Course, author: User) -> tuple[Patient, Patient]:
    maya = await _ensure_chart(db, "CASE-10001", lambda: _maya(phar, author))
    andre = await _ensure_chart(db, "CASE-10002", lambda: _andre(pt, author))
    gloria = await _ensure_chart(db, "CASE-10003", lambda: _gloria(phar, author))
    await _ensure_answer_key(db, maya, author, _maya_key())
    await _ensure_answer_key(db, andre, author, _andre_key())
    await _ensure_answer_key(db, gloria, author, _gloria_key())
    await db.flush()
    return maya, andre


def _patient(**kwargs) -> Patient:
    return Patient(
        mrn=kwargs["mrn"],
        first_name=kwargs["first"],
        last_name=kwargs["last"],
        preferred_name=kwargs.get("preferred"),
        dob=date.fromisoformat(kwargs["dob"]),
        sex_at_birth=kwargs["sex"],
        pronouns=kwargs.get("pronouns"),
        course_id=kwargs["course"].id,
        mode=kwargs["mode"],
        case_key=kwargs["case_key"],
        owner_id=kwargs["owner"].id if kwargs.get("owner") else None,
        practice_label=kwargs.get("label"),
        chief_complaint=kwargs["cc"],
        hpi=kwargs["hpi"],
        lifecycle=kwargs["lifecycle"],
        encounter_status=kwargs["encounter_status"],
        care_setting=kwargs["care"],
        program=kwargs.get("program"),
        family_history=kwargs["family"],
        surgical_history=kwargs["surgical"],
        social_history=kwargs["social"],
        insurance_payer=kwargs.get("payer"),
        insurance_member_id=kwargs.get("member"),
        insurance_group_number=kwargs.get("group"),
        emergency_contact_name=kwargs.get("em_name"),
        emergency_contact_phone=kwargs.get("em_phone"),
        emergency_contact_relationship=kwargs.get("em_rel"),
        code_status=kwargs.get("code_status", "Full code"),
        advance_directive_notes=kwargs.get("advance_notes"),
        hipaa_on_file=bool(kwargs.get("hipaa", True)),
        hipaa_signed_at=_BASELINE_VITAL if kwargs.get("hipaa", True) else None,
        hipaa_note="Simulated HIPAA acknowledgment on file." if kwargs.get("hipaa", True) else None,
        is_training=True,
        encounters=[make_encounter(
            visit_type=kwargs["encounter_type"],
            when=date(2026, 9, 22),
            status=kwargs["encounter_status"],
            care_setting=kwargs["care"],
            chief_complaint=kwargs["cc"],
        )],
    )


async def _mixed_names(db, phar, pt, daniel, luis, gerardo, joe, pharmacy, therapy, hashed) -> None:
    role = await db.scalar(select(Role).where(Role.code == "student"))
    clinic = therapy  # PHYT 6310 is a physical therapy course.
    roster = [
        ("mateo.flores@miners.utep.edu", "Mateo", "Flores", "800701001", "1001", phar, pharmacy),
        ("sofia.herrera@miners.utep.edu", "Sofia", "Herrera", "800701002", "1002", phar, pharmacy),
        ("adrian.medina@miners.utep.edu", "Adrian", "Medina", "800701003", "1003", phar, pharmacy),
        ("noah.garcia@miners.utep.edu", "Noah", "Garcia", "800701004", "1004", phar, pharmacy),
        ("maria.gonzalez@miners.utep.edu", "Maria", "Gonzalez", "800703001", "3301", phar, pharmacy),
        ("diego.ramirez@miners.utep.edu", "Diego", "Ramirez", "800703002", "3302", phar, pharmacy),
        ("carlos.mendoza@miners.utep.edu", "Carlos", "Mendoza", "800702001", "2001", pt, clinic),
        ("emily.navarro@miners.utep.edu", "Emily", "Navarro", "800702002", "2002", pt, clinic),
        ("jacob.salinas@miners.utep.edu", "Jacob", "Salinas", "800702003", "2003", pt, clinic),
        ("andres.morales@miners.utep.edu", "Andres", "Morales", "800704001", "4401", pt, clinic),
        ("valeria.castillo@miners.utep.edu", "Valeria", "Castillo", "800704002", "4402", pt, clinic),
    ]
    users = {}
    for email, first, last, uid, phone, course, disc in roster:
        user = await _person(db, email, first, last, uid, phone, hashed)
        await _member(db, user, course, role, disc)
        users[email] = user

    async def chart(mrn, first, last, dob, sex, course, mode, owner, visit, cc, med, dose, problem, code, lab=None):
        etype = "Office visit" if course is phar else "PT evaluation"
        row = await _ensure_chart(db, mrn, lambda: _patient(
            mrn=mrn, first=first, last=last, dob=dob, sex=sex,
            pronouns="she/her" if sex == "Female" else "he/him",
            course=course, mode=mode, case_key=mrn.lower(),
            label=f"Practice: {problem}" if mode == "practice" else None,
            owner=owner, cc=cc, hpi=cc,
            lifecycle="Active", encounter_status=visit, care="Outpatient",
            family="Noncontributory.", surgical="None.", social="Lives in El Paso. No current tobacco.",
            encounter_type=etype,
        ))
        await db.refresh(row, attribute_names=list(_CHART_TREE))
        inhaled = med == "Albuterol"
        _maybe_med(
            row, med, dose=dose, route="Inhaled" if inhaled else "PO",
            frequency="Every 4 hours as needed" if inhaled else "Once daily", indication=problem,
        )
        _maybe_problem(row, problem, code=code, since="2024")
        _maybe_vital(row, "BP", "124/76 mmHg")
        _maybe_vital(row, "Pulse", "72 bpm")
        if lab:
            _maybe_lab(row, lab[0], date(2026, 10, 1), value=lab[1], unit=lab[2], reference_range=lab[3], flag=lab[4])
        if mode == "practice" and not row.snapshot:
            row.snapshot = await _chart_snapshot(db, row)
        return row

    charts = {
        "TR-X-PADILLA": await chart("TR-X-PADILLA", "Ricardo", "Padilla", "1970-05-29", "Male", phar, "practice", None, "In progress", "Chest tightness after he skips his evening water pill.", "Furosemide", "40 mg", "Chronic systolic heart failure", "I50.22", ("BNP", "910", "pg/mL", "<100", "H")),
        "TR-X-LUNA": await chart("TR-X-LUNA", "Patricia", "Luna", "1972-02-12", "Female", phar, "practice", None, "In progress", "Blood pressure still high on two medicines.", "Lisinopril", "20 mg", "Essential hypertension", "I10"),
        "TR-X-RIVERA": await chart("TR-X-RIVERA", "Manuel", "Rivera", "1968-08-03", "Male", phar, "practice", None, "Checked out", "Morning sugars in the 160s.", "Metformin", "1000 mg", "Type 2 diabetes mellitus", "E11.9", ("Hemoglobin A1C", "7.4", "%", "4.0–5.6", "H")),
        "TR-X-MORALES": await chart("TR-X-MORALES", "Guadalupe", "Morales", "1956-12-12", "Female", phar, "practice", None, "In progress", "Blood pressure still high. Takes her medicine with breakfast.", "Lisinopril", "20 mg", "Essential hypertension", "I10", ("Potassium", "5.4", "mmol/L", "3.5–5.1", "H")),
        "TR-X-HERNANDEZ": await chart("TR-X-HERNANDEZ", "Jose", "Hernandez", "1964-03-21", "Male", phar, "practice", None, "In progress", "Refill on metformin. Sugars better since he cut soda.", "Metformin", "1000 mg", "Type 2 diabetes mellitus", "E11.9"),
        "TR-X-FUENTES": await chart("TR-X-FUENTES", "Andrea", "Fuentes", "1985-04-24", "Female", pt, "practice", None, "In progress", "Right shoulder pain after a fall last week.", "Ibuprofen", "400 mg", "Pain in right shoulder", "M25.511", ("CRP", "18", "mg/L", "<10", "H")),
        "TR-X-PATEL": await chart("TR-X-PATEL", "Anika", "Patel", "2004-08-14", "Female", pt, "practice", None, "In progress", "Ankle sprain from basketball, two weeks ago.", "Ibuprofen", "400 mg", "Sprain of right ankle", "S93.401A"),
        "TR-X-AGUILAR": await chart("TR-X-AGUILAR", "Beatriz", "Aguilar", "1974-08-30", "Female", pt, "practice", None, "In progress", "Right knee pain after a fall in the kitchen.", "Acetaminophen", "500 mg", "Pain in right knee", "M25.561"),
        "TR-X-WALKER": await chart("TR-X-WALKER", "Raymond", "Walker", "1950-07-04", "Male", phar, "assessment", users["mateo.flores@miners.utep.edu"], "In progress", "Home readings still in the 150s after a ministroke scare.", "Amlodipine", "5 mg", "Essential hypertension", "I10", ("LDL cholesterol", "128", "mg/dL", "<70", "H")),
        "TR-X-BAKER": await chart("TR-X-BAKER", "Dorothy", "Baker", "1948-05-08", "Female", phar, "assessment", users["mateo.flores@miners.utep.edu"], "Checked out", "Lightheaded after her blood pressure medicine was raised.", "Lisinopril", "20 mg", "Essential hypertension", "I10"),
        "TR-X-ROMERO": await chart("TR-X-ROMERO", "Gabriel", "Romero", "1988-02-10", "Male", phar, "assessment", users["sofia.herrera@miners.utep.edu"], "In progress", "Says his rescue inhaler makes his heart race.", "Albuterol", "2 puffs", "Mild intermittent asthma", "J45.20"),
        "TR-X-KIM": await chart("TR-X-KIM", "Steven", "Kim", "1985-05-02", "Male", phar, "assessment", users["sofia.herrera@miners.utep.edu"], "In progress", "Ankle swelling on his calcium channel blocker.", "Amlodipine", "10 mg", "Essential hypertension", "I10"),
        "TR-X-TRAN": await chart("TR-X-TRAN", "Minh", "Tran", "1966-01-09", "Male", phar, "assessment", users["adrian.medina@miners.utep.edu"], "In progress", "Heartburn most nights. Takes calcium at bedtime.", "Omeprazole", "20 mg", "Gastro-esophageal reflux disease", "K21.9"),
        "TR-X-MILLER": await chart("TR-X-MILLER", "Susan", "Miller", "1979-07-19", "Female", phar, "assessment", users["adrian.medina@miners.utep.edu"], "Checked out", "Bruising on warfarin. Missed two doses last week.", "Warfarin", "5 mg", "Atrial fibrillation", "I48.91"),
        "TR-X-ACOSTA": await chart("TR-X-ACOSTA", "Brenda", "Acosta", "1990-03-12", "Female", phar, "assessment", users["noah.garcia@miners.utep.edu"], "In progress", "Morning sugars in the 180s on metformin alone.", "Metformin", "500 mg", "Type 2 diabetes mellitus", "E11.9"),
        "TR-X-JOHANSEN": await chart("TR-X-JOHANSEN", "Erik", "Johansen", "1955-11-02", "Male", phar, "assessment", users["noah.garcia@miners.utep.edu"], "Checked out", "Calf cramps on his water pill.", "Hydrochlorothiazide", "25 mg", "Essential hypertension", "I10"),
        "TR-X-DIAZ": await chart("TR-X-DIAZ", "Laura", "Diaz", "1980-09-16", "Female", phar, "assessment", users["noah.garcia@miners.utep.edu"], "Checked out", "Still tired in the afternoons. Takes her thyroid pill with coffee.", "Levothyroxine", "75 mcg", "Hypothyroidism", "E03.9", ("TSH", "6.2", "mIU/L", "0.4–4.0", "H")),
        "TR-X-SALAZAR": await chart("TR-X-SALAZAR", "Roberto", "Salazar", "1952-09-03", "Male", phar, "assessment", users["maria.gonzalez@miners.utep.edu"], "In progress", "Chest tightness when he walks to the store.", "Furosemide", "20 mg", "Chronic systolic heart failure", "I50.22", ("BNP", "640", "pg/mL", "<100", "H")),
        "TR-X-VEGA": await chart("TR-X-VEGA", "Leticia", "Vega", "1959-02-14", "Female", phar, "assessment", users["maria.gonzalez@miners.utep.edu"], "Checked out", "Swelling in both ankles since the calcium channel blocker.", "Amlodipine", "10 mg", "Essential hypertension", "I10"),
        "TR-X-CRUZ": await chart("TR-X-CRUZ", "Isabel", "Cruz", "1988-06-19", "Female", phar, "assessment", users["diego.ramirez@miners.utep.edu"], "In progress", "Migraines most weeks. Uses the rescue medicine often.", "Sumatriptan", "50 mg", "Migraine, unspecified", "G43.909"),
        "TR-X-DELGADO": await chart("TR-X-DELGADO", "Fernando", "Delgado", "1970-11-07", "Male", phar, "assessment", users["diego.ramirez@miners.utep.edu"], "Checked out", "Muscle aches after the statin was increased.", "Atorvastatin", "40 mg", "Hyperlipidemia", "E78.5"),
        "TR-X-JACKSON": await chart("TR-X-JACKSON", "Terrence", "Jackson", "1978-09-23", "Male", pt, "assessment", users["carlos.mendoza@miners.utep.edu"], "In progress", "Left shoulder pain after a weekend of painting.", "Ibuprofen", "400 mg", "Pain in left shoulder", "M25.512"),
        "TR-X-COLLINS": await chart("TR-X-COLLINS", "Megan", "Collins", "1996-01-29", "Female", pt, "assessment", users["carlos.mendoza@miners.utep.edu"], "In progress", "Right knee stiffness after ACL repair.", "Ibuprofen", "400 mg", "Status post right ACL reconstruction", "M23.91"),
        "TR-X-WRIGHT": await chart("TR-X-WRIGHT", "Angela", "Wright", "1982-06-06", "Female", pt, "assessment", users["emily.navarro@miners.utep.edu"], "In progress", "Right wrist stiffness after a fall.", "Acetaminophen", "500 mg", "Pain in right wrist", "M25.531"),
        "TR-X-LIU": await chart("TR-X-LIU", "Grace", "Liu", "1986-01-15", "Female", pt, "assessment", users["emily.navarro@miners.utep.edu"], "Checked out", "Low back pain after a long drive.", "Naproxen", "220 mg", "Low back pain", "M54.50"),
        "TR-X-PRICE": await chart("TR-X-PRICE", "Karen", "Price", "1987-04-18", "Female", pt, "assessment", users["jacob.salinas@miners.utep.edu"], "In progress", "Neck pain that started at her desk.", "Ibuprofen", "400 mg", "Cervicalgia", "M54.2"),
        "TR-X-NELSON": await chart("TR-X-NELSON", "Frank", "Nelson", "1986-10-03", "Male", pt, "assessment", users["jacob.salinas@miners.utep.edu"], "Checked out", "Ankle still swollen two weeks after a sprain.", "Ibuprofen", "400 mg", "Sprain of right ankle", "S93.401A"),
        "TR-X-GALLEGOS": await chart("TR-X-GALLEGOS", "Hector", "Gallegos", "1983-04-02", "Male", pt, "assessment", users["andres.morales@miners.utep.edu"], "In progress", "Low back pain after a warehouse shift.", "Naproxen", "220 mg", "Low back pain", "M54.50"),
        "TR-X-IBARRA": await chart("TR-X-IBARRA", "Yolanda", "Ibarra", "1961-01-28", "Female", pt, "assessment", users["andres.morales@miners.utep.edu"], "Checked out", "Shoulder stiffness. Hard to reach the top shelf.", "Ibuprofen", "400 mg", "Pain in right shoulder", "M25.511"),
        "TR-X-ORTIZ": await chart("TR-X-ORTIZ", "Camila", "Ortiz", "1995-07-11", "Female", pt, "assessment", users["valeria.castillo@miners.utep.edu"], "In progress", "Ankle sprain from a soccer game last week.", "Ibuprofen", "400 mg", "Sprain of right ankle", "S93.401A"),
        "TR-X-SOTO": await chart("TR-X-SOTO", "Rafael", "Soto", "1967-05-16", "Male", pt, "assessment", users["valeria.castillo@miners.utep.edu"], "Checked out", "Neck pain from driving a delivery route.", "Acetaminophen", "500 mg", "Cervicalgia", "M54.2"),
        "TR-X-CHAVEZ": await chart("TR-X-CHAVEZ", "Alejandra", "Chavez", "2001-06-01", "Female", pt, "assessment", luis, "In progress", "Low back pain after a lifting shift.", "Naproxen", "220 mg", "Low back pain", "M54.50"),
    }

    pharm_pending = {"reason": "Follow-up from last week.", "recommendations": "Review the dose and what to watch for."}
    pharm_back = {"reason": "Student plan is too thin.", "recommendations": "Change the medicine."}
    pt_pending = {"subjective": "Pain with the activity that brought them in.", "measures": "Motion limited.", "plan": "Practice the movement. Recheck next visit."}
    pt_back = {"subjective": "Still limited.", "plan": "Keep going."}
    notes = [
        ("TR-X-WALKER", "mateo.flores@miners.utep.edu", "pending_review", gerardo, pharm_pending, None),
        ("TR-X-BAKER", "mateo.flores@miners.utep.edu", "returned", gerardo, pharm_back, "Name the dose you want her back on."),
        ("TR-X-ROMERO", "sofia.herrera@miners.utep.edu", "pending_review", gerardo, pharm_pending, None),
        ("TR-X-KIM", "sofia.herrera@miners.utep.edu", "returned", joe, pharm_back, "Offer the replacement medicine, not only a stop."),
        ("TR-X-TRAN", "adrian.medina@miners.utep.edu", "pending_review", joe, pharm_pending, None),
        ("TR-X-MILLER", "adrian.medina@miners.utep.edu", "returned", gerardo, pharm_back, "Say what the next INR should be."),
        ("TR-X-ACOSTA", "noah.garcia@miners.utep.edu", "pending_review", gerardo, pharm_pending, None),
        ("TR-X-JOHANSEN", "noah.garcia@miners.utep.edu", "returned", gerardo, pharm_back, "Check the potassium before you stop the water pill."),
        ("TR-X-DIAZ", "noah.garcia@miners.utep.edu", "cosigned", joe, pharm_pending, None),
        ("TR-X-SALAZAR", "maria.gonzalez@miners.utep.edu", "pending_review", gerardo, pharm_pending, None),
        ("TR-X-VEGA", "maria.gonzalez@miners.utep.edu", "returned", gerardo, pharm_back, "Name the medicine you would use instead."),
        ("TR-X-CRUZ", "diego.ramirez@miners.utep.edu", "pending_review", gerardo, pharm_pending, None),
        ("TR-X-DELGADO", "diego.ramirez@miners.utep.edu", "returned", gerardo, pharm_back, "Name a dose he could try before you stop the statin."),
        ("TR-X-JACKSON", "carlos.mendoza@miners.utep.edu", "pending_review", gerardo, pt_pending, None),
        ("TR-X-COLLINS", "carlos.mendoza@miners.utep.edu", "returned", gerardo, pt_back, "Add the flexion you want by next week, and one exercise with sets and reps."),
        ("TR-X-WRIGHT", "emily.navarro@miners.utep.edu", "pending_review", gerardo, pt_pending, None),
        ("TR-X-LIU", "emily.navarro@miners.utep.edu", "returned", gerardo, pt_back, "Add today's pain score and one exercise with sets and reps."),
        ("TR-X-PRICE", "jacob.salinas@miners.utep.edu", "pending_review", gerardo, pt_pending, None),
        ("TR-X-NELSON", "jacob.salinas@miners.utep.edu", "returned", gerardo, pt_back, "Add a swelling measure and the next visit goal."),
        ("TR-X-GALLEGOS", "andres.morales@miners.utep.edu", "pending_review", gerardo, pt_pending, None),
        ("TR-X-IBARRA", "andres.morales@miners.utep.edu", "returned", gerardo, pt_back, "Add the range you measured and one exercise with sets and reps."),
        ("TR-X-ORTIZ", "valeria.castillo@miners.utep.edu", "pending_review", gerardo, pt_pending, None),
        ("TR-X-SOTO", "valeria.castillo@miners.utep.edu", "returned", gerardo, pt_back, "Add today's rotation and a goal for the next visit."),
        ("TR-X-CHAVEZ", "luis", "pending_review", gerardo, pt_pending, None),
    ]
    for index, (mrn, author_key, status, reviewer, content, comment) in enumerate(notes):
        author = luis if author_key == "luis" else users[author_key]
        patient = charts[mrn]
        disc = pharmacy if patient.course_id == phar.id else therapy
        template = "pharmacy_mtm" if disc is pharmacy else "pt_daily_soap"
        signed = datetime(2026, 9, 11, 10 + (index % 6), tzinfo=timezone.utc)
        updated = datetime(2026, 9, 16, 9 + (index % 6), tzinfo=timezone.utc)
        note = await _ensure_note(
            db, patient, author, disc, reviewer if status != "draft" else None,
            status=status, template_id=template, content=content, diagnoses=[],
            created=signed, signed=None if status == "draft" else signed, updated=updated,
            cosigned=updated if status == "cosigned" else None,
            cosigned_by=reviewer if status == "cosigned" else None,
        )
        if comment:
            await _ensure_comment(db, note, reviewer, "returned", comment)

    await _ensure_appointment(db, charts["TR-X-PADILLA"].id, datetime(2026, 10, 9, 15, tzinfo=timezone.utc), "Heart failure check", "Pharmacy clinic")
    await _ensure_appointment(db, charts["TR-X-MORALES"].id, datetime(2026, 10, 12, 15, tzinfo=timezone.utc), "Blood pressure follow-up", "Pharmacy clinic")
    await _ensure_appointment(db, charts["TR-X-AGUILAR"].id, datetime(2026, 10, 15, 16, tzinfo=timezone.utc), "Knee evaluation", "Physical Therapy")
    await _ensure_audit(db, daniel.id, "chart.view", "patient", charts["TR-X-PADILLA"].id, phar.id, datetime(2026, 10, 5, 14, 10, tzinfo=timezone.utc))
    await _ensure_audit(db, users["maria.gonzalez@miners.utep.edu"].id, "note.sign_submit", "note", charts["TR-X-SALAZAR"].id, phar.id, datetime(2026, 10, 2, 15, 20, tzinfo=timezone.utc))
    await _ensure_audit(db, users["andres.morales@miners.utep.edu"].id, "chart.view", "patient", charts["TR-X-GALLEGOS"].id, pt.id, datetime(2026, 10, 4, 11, 5, tzinfo=timezone.utc))
    await _deactivate_demo(db, users["noah.garcia@miners.utep.edu"], phar, role, gerardo)


async def _deactivate_demo(db, student: User, course: Course, role: Role, actor: User) -> None:
    membership = await db.scalar(
        select(CourseMembership).where(
            CourseMembership.user_id == student.id,
            CourseMembership.course_id == course.id,
            CourseMembership.role_id == role.id,
        )
    )
    if membership is None or membership.deactivated_at is not None:
        return
    membership.deactivated_at = datetime.now(timezone.utc)
    membership.deactivated_by_id = actor.id


async def _ensure_fresh_pt_visit(db, andre: Patient, pt: Course, gerardo: User) -> None:
    """A PT student with an untouched copy of the Andre Brooks case, ready to start the visit.

    Luis's copy is a finished demo for review; this one is a newly assigned case.
    """
    from app.services.charts import assign_case

    student = await _user_by_email(db, "carlos.mendoza@miners.utep.edu")
    if student is None:
        return
    has_copy = await db.scalar(
        select(Patient.id).where(
            Patient.owner_id == student.id, Patient.case_key == andre.case_key, Patient.deleted_at.is_(None),
        )
    )
    if has_copy is None:
        await assign_case(db, source=andre, owner=student, actor=gerardo, role="instructor", course_id=pt.id, ip=None)


async def _ensure_fresh_pharmacy_visit(db, phar: Course, gerardo: User) -> None:
    """Clarissa's student account gets an untouched copy of the Gloria Ramos case, ready to start.

    It is the pharmacy walkthrough for the class demo. Her two graded assignments stay as they are.
    The copy is only added when she has none, so a started or finished copy is never replaced.
    """
    from app.services.charts import assign_case

    student = await _user_by_email(db, CLARISSA)
    gloria = await db.scalar(select(Patient).where(Patient.mrn == "CASE-10003", Patient.mode == "case"))
    if student is None or gloria is None:
        return
    has_copy = await db.scalar(
        select(Patient.id).where(
            Patient.owner_id == student.id, Patient.case_key == gloria.case_key, Patient.deleted_at.is_(None),
        )
    )
    if has_copy is None:
        await assign_case(db, source=gloria, owner=student, actor=gerardo, role="instructor", course_id=phar.id, ip=None)


async def _user_by_email(db, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == email))


async def ensure_live_demo() -> None:
    """Add the Sprint 3 sample cases when this database already has the demo accounts.

    Startup runs this after migrations. It does not create logins or change passwords.
    It renames placeholder records left by older seeds, adds the simulation patients, and
    hides demo clutter (soft delete only). Noah Garcia is marked inactive only the first
    time the pharmacy case is added.
    """
    async with AsyncSessionLocal() as db:
        phar = await db.scalar(select(Course).where(Course.code == "PHAR 5320").order_by(Course.term.desc()))
        pt = await db.scalar(select(Course).where(Course.code == "PHYT 6310").order_by(Course.term.desc()))
        pharmacy = await db.scalar(select(Discipline).where(Discipline.code == "pharmacy"))
        therapy = await db.scalar(select(Discipline).where(Discipline.code == "physical_therapy"))
        gerardo = await _user_by_email(db, "gerardo.sillas@utep.edu")
        ana = await _user_by_email(db, "ana.rios@miners.utep.edu")
        clarissa = await _user_by_email(db, "clarissa.dominguez@miners.utep.edu")
        luis = await _user_by_email(db, "luis.ortega@miners.utep.edu")
        student = await db.scalar(select(Role).where(Role.code == "student"))
        if not all([phar, pt, pharmacy, therapy, gerardo, ana, clarissa, luis, student]):
            print("Live demo skipped: demo courses or accounts are not on this database.")
            return
        await _legacy_cleanup(db)
        noah = await _user_by_email(db, "noah.garcia@miners.utep.edu")
        already = await db.scalar(select(Patient.id).where(Patient.mrn == "CASE-10001"))
        maya, andre = await _ensure_cases(db, phar, pt, gerardo)
        if not andre.prefill_sections:
            # Let Fill from chart pull the PT flowsheet into the daily note (older databases included).
            andre.prefill_sections = ["chief_complaint", "vitals", "therapy", "diagnoses"]
        await _demo_case_work(db, maya, andre, ana, clarissa, luis, gerardo, pharmacy, therapy)
        await _ensure_fresh_pt_visit(db, andre, pt, gerardo)
        await _ensure_fresh_pharmacy_visit(db, phar, gerardo)
        await _simulations(db, gerardo)
        await _clarissa_pt_charts(db)
        await _clarissa_open_case(db)
        await _clarissa_work(db, gerardo)
        await _retire_clutter(db)
        await _demo_practice(db)
        if already is None and noah is not None:
            await _deactivate_demo(db, noah, phar, student, gerardo)
        await db.commit()
    print("Live demo cases are in place.")


async def _repair_demo(db) -> None:
    charts = (
        await db.scalars(select(Patient).options(
            selectinload(Patient.allergies), selectinload(Patient.vitals), selectinload(Patient.encounters),
        ))
    ).all()
    for chart in charts:
        if chart.mode in {"assessment", "practice"} and chart.encounter_status in PRE_VISIT:
            chart.encounter_status = "In progress"
            for visit in chart.encounters:
                if visit.closed_at is None and visit.status in PRE_VISIT:
                    visit.status = "In progress"
        elif chart.encounter_status == "Waiting":
            chart.encounter_status = "Checked in"
        for allergy in chart.allergies:
            wanted = _allergy_category(allergy.substance)
            if allergy.category != wanted and allergy.substance in _FOOD_ALLERGIES | _ENV_ALLERGIES:
                allergy.category = wanted
        for vital in chart.vitals:
            vital.value = _normalize_vital(vital.label, vital.value)
            if vital.recorded_at is None:
                vital.recorded_at = _BASELINE_VITAL
                if not vital.recorded_by_name:
                    vital.recorded_by_name = "Chart baseline"
    courses = (await db.scalars(select(Course))).all()
    for course in courses:
        if course.grading_guide is None and course.rubric_file_name:
            course.grading_guide = _guide_for(course.rubric_file_name)


# Reference data that a reset keeps. Everything else (people, courses, charts, notes,
# audit history, sign-in tokens) is removed so the seed can rebuild a clean demo.
KEEP_ON_RESET = frozenset({"alembic_version", "permissions", "roles", "role_permissions", "disciplines", "sim_lab_rooms"})


async def _reset_tables(db) -> list[str]:
    rows = await db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"))
    return [name for (name,) in rows.all() if name not in KEEP_ON_RESET]


async def reset_counts(db) -> dict[str, int]:
    """Rows a reset would delete, per table."""
    counts = {}
    for name in await _reset_tables(db):
        counts[name] = int(await db.scalar(text(f'SELECT count(*) FROM "{name}"')) or 0)
    return counts


async def reset_demo_data(db) -> None:
    """Delete every person, course, chart and log row, keeping reference data and the sim lab rooms."""
    tables = await _reset_tables(db)
    if tables:
        # audit_events refuses TRUNCATE (append-only, B-20). This deliberate, confirmed reset is the one
        # exception: lift that guard inside this transaction only. Row edits and deletes stay blocked.
        guarded = "audit_events" in tables
        if guarded:
            await db.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_no_truncate"))
        await db.execute(text("TRUNCATE " + ", ".join(f'"{name}"' for name in tables) + " CASCADE"))
        if guarded:
            await db.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_no_truncate"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed EHR reference data")
    parser.add_argument("--admin-email", help="Create an extra admin account with this email")
    parser.add_argument(
        "--reset", action="store_true",
        help="Delete all people, courses, charts, notes and logs first, then seed a clean demo. Cannot be undone.",
    )
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt for --reset")
    args = parser.parse_args()
    password = None
    if args.admin_email:
        from app.core.password_policy import MIN_LENGTH, password_problem

        password = getpass.getpass(f"Admin password (min {MIN_LENGTH} chars): ")
        problem = password_problem(password, email=args.admin_email)
        if problem:
            raise SystemExit(problem)
        if password != getpass.getpass("Confirm password: "):
            raise SystemExit("Passwords don't match.")
    if args.reset and _demo_password() is None:
        raise SystemExit("Set SEED_DEMO_PASSWORD before --reset, or the demo accounts can't be recreated.")

    async def _run() -> None:
        if args.reset:
            async with AsyncSessionLocal() as db:
                counts = await reset_counts(db)
                print("A reset deletes these rows (reference data and sim lab rooms are kept):")
                for name, count in counts.items():
                    if count:
                        print(f"  {name}: {count}")
                if not args.yes and input("Type RESET to continue: ").strip() != "RESET":
                    await engine.dispose()
                    raise SystemExit("Reset cancelled. Nothing was deleted.")
                await reset_demo_data(db)
                await db.commit()
            print("Demo data cleared.")
        await seed(args.admin_email, password)
        # The sample cases (Maya Chen, Andre Brooks) and their assigned copies. Production startup runs this too.
        await ensure_live_demo()
        await engine.dispose()

    asyncio.run(_run())


if __name__ == "__main__":
    main()
