import uuid
from typing import Annotated

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.models.clinical import Appointment, Patient, Referral
from app.models.user import Discipline, User
from app.schemas.clinical import (
    AppointmentOut,
    AppointmentPatch,
    AppointmentWrite,
    ReferralCreate,
    ReferralOut,
    ReferralUpdate,
)
from app.services.access import can, ensure_course_open, full_name, memberships_for, require, require_course
from app.services.audit import log_event
from app.services.charts import ensure_student_may_chart, ensure_visible, load_patient
from app.services.serialize import appointment_out, referral_out

router = APIRouter(tags=["scheduling"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/patients/{patient_id}/appointments", response_model=list[AppointmentOut])
async def list_appointments(
    patient_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    request: Request,
    role: Annotated[str, Query()],
):
    patient = await load_patient(db, patient_id)
    rows = await memberships_for(db, user.id)
    await ensure_visible(db, patient, user, role, rows, request_ip=_ip(request))
    items = (
        await db.scalars(select(Appointment).where(Appointment.patient_id == patient.id).order_by(Appointment.when))
    ).all()
    return [appointment_out(item, await _name(db, item.created_by_id)) for item in items]


async def _name(db, user_id) -> str | None:
    if user_id is None:
        return None
    person = await db.get(User, user_id)
    return full_name(person) if person else None


def _ensure_may_book(patient: Patient, user: User, role: str) -> None:
    """Instructors schedule when they build or run a case; a student books follow-ups on a chart they work."""
    if can(role, "patient:update_status") or can(role, "case:author"):
        return
    if role != "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't schedule appointments.")
    if patient.mode == "case":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only instructors schedule on a case master.")
    ensure_student_may_chart(patient, user, role)


@router.post("/patients/{patient_id}/appointments", response_model=AppointmentOut)
async def book_appointment(
    patient_id: uuid.UUID,
    body: AppointmentWrite,
    db: DbSession,
    user: CurrentUser,
    request: Request,
    role: Annotated[str, Query()],
):
    patient = await load_patient(db, patient_id)
    rows = await memberships_for(db, user.id)
    await ensure_visible(db, patient, user, role, rows, request_ip=_ip(request))
    await ensure_course_open(db, patient.course_id)
    _ensure_may_book(patient, user, role)
    when = body.when if body.when.tzinfo else body.when.replace(tzinfo=timezone.utc)
    item = Appointment(
        patient_id=patient.id,
        when=when,
        kind=body.kind.strip(),
        with_whom=body.with_whom.strip(),
        notes=(body.notes or "").strip() or None,
        status="scheduled",
        created_by_id=user.id,
    )
    db.add(item)
    await db.flush()
    await log_event(
        db,
        action="appointment.create",
        entity_type="patient",
        entity_id=str(patient.id),
        actor_user_id=user.id,
        course_id=patient.course_id,
        ip_address=_ip(request),
        detail=f"{item.kind} with {item.with_whom} on {when.date().isoformat()}",
    )
    await db.commit()
    return appointment_out(item, full_name(user))


@router.patch("/appointments/{appointment_id}", response_model=AppointmentOut)
async def change_appointment(
    appointment_id: uuid.UUID,
    body: AppointmentPatch,
    db: DbSession,
    user: CurrentUser,
    request: Request,
    role: Annotated[str, Query()],
):
    item = await db.get(Appointment, appointment_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appointment not found.")
    patient = await load_patient(db, item.patient_id)
    rows = await memberships_for(db, user.id)
    await ensure_visible(db, patient, user, role, rows, request_ip=_ip(request))
    await ensure_course_open(db, patient.course_id)
    _ensure_may_book(patient, user, role)
    changes = body.model_dump(exclude_unset=True)
    if "when" in changes and changes["when"] is not None:
        when = changes["when"]
        item.when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    for field in ("kind", "with_whom"):
        if changes.get(field):
            setattr(item, field, changes[field].strip())
    if "notes" in changes:
        item.notes = (changes["notes"] or "").strip() or None
    if changes.get("status"):
        item.status = changes["status"]
    await log_event(
        db,
        action="appointment.update",
        entity_type="patient",
        entity_id=str(patient.id),
        actor_user_id=user.id,
        course_id=patient.course_id,
        ip_address=_ip(request),
        detail=", ".join(sorted(changes)) or "no change",
    )
    await db.commit()
    return appointment_out(item, await _name(db, item.created_by_id))


@router.get("/patients/{patient_id}/referrals", response_model=list[ReferralOut])
async def list_referrals(
    patient_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    request: Request,
    role: Annotated[str, Query()],
):
    patient = await load_patient(db, patient_id)
    rows = await memberships_for(db, user.id)
    await ensure_visible(db, patient, user, role, rows, request_ip=_ip(request))
    items = (await db.scalars(select(Referral).where(Referral.patient_id == patient.id))).all()
    return [referral_out(item) for item in items]


@router.post("/patients/{patient_id}/referrals", response_model=ReferralOut)
async def create_referral(
    patient_id: uuid.UUID,
    body: ReferralCreate,
    db: DbSession,
    user: CurrentUser,
    request: Request,
    role: Annotated[str, Query()],
):
    patient = await load_patient(db, patient_id)
    rows = await memberships_for(db, user.id)
    await ensure_visible(db, patient, user, role, rows, request_ip=_ip(request))
    await ensure_course_open(db, patient.course_id)
    require(role, "referral:create", "Your role can't create referrals.")
    ensure_student_may_chart(patient, user, role)
    discipline = await db.scalar(select(Discipline).where(Discipline.code == body.to_discipline))
    if discipline is None:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown discipline.")
    referral = Referral(
        patient_id=patient.id,
        to_discipline_id=discipline.id,
        reason=body.reason,
        urgency=body.urgency,
        created_by_id=user.id,
    )
    db.add(referral)
    await db.flush()
    await log_event(
        db,
        action="referral.create",
        entity_type="patient",
        entity_id=str(patient.id),
        actor_user_id=user.id,
        course_id=patient.course_id,
        ip_address=_ip(request),
        detail=f"to {body.to_discipline}",
    )
    await db.commit()
    stored = await db.get(Referral, referral.id)
    return referral_out(stored)



def _seat_discipline(rows, course_id: uuid.UUID, role: str) -> str | None:
    for row in rows:
        if row.course_id == course_id and row.role.code == role and row.discipline is not None:
            return row.discipline.code
    return None


async def _student_can_see(db, patient: Patient, user: User) -> bool:
    if patient.mode == "practice" and patient.owner_id is None:
        return True
    if patient.mode == "simulation":
        from app.services.simulation import station_for

        return await station_for(db, patient.id, user.id) is not None
    return patient.owner_id == user.id


@router.get("/referrals", response_model=list[ReferralOut], response_model_exclude_none=True)
async def referral_queue(
    db: DbSession,
    user: CurrentUser,
    course_id: Annotated[uuid.UUID, Query()],
    role: Annotated[str, Query()],
):
    """Referrals waiting on a discipline. Instructors see the course; a student sees referrals
    to their own discipline on charts they are allowed to open."""
    rows = await memberships_for(db, user.id)
    require_course(role, course_id, user, rows)
    query = (
        select(Referral, Patient)
        .join(Patient, Patient.id == Referral.patient_id)
        .where(Patient.course_id == course_id, Patient.deleted_at.is_(None), Patient.mode != "case")
        .order_by(Referral.created_at.desc())
    )
    staff = can(role, "note:cosign") or can(role, "case:author")
    discipline = None
    if not staff:
        if role != "student":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't view referrals.")
        discipline = _seat_discipline(rows, course_id, role)
        if discipline is None:
            return []
        query = query.join(Discipline, Discipline.id == Referral.to_discipline_id).where(Discipline.code == discipline)
    result = []
    for referral, patient in (await db.execute(query)).all():
        if not staff and not await _student_can_see(db, patient, user):
            continue
        result.append(referral_out(referral, patient))
    return result


@router.patch("/referrals/{referral_id}", response_model=ReferralOut, response_model_exclude_none=True)
async def respond_to_referral(
    referral_id: uuid.UUID,
    body: ReferralUpdate,
    db: DbSession,
    user: CurrentUser,
    request: Request,
    role: Annotated[str, Query()],
):
    referral = await db.get(Referral, referral_id)
    if referral is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral not found.")
    patient = await load_patient(db, referral.patient_id)
    rows = await memberships_for(db, user.id)
    await ensure_visible(db, patient, user, role, rows, request_ip=_ip(request))
    await ensure_course_open(db, patient.course_id)
    staff = can(role, "note:cosign") or can(role, "case:author")
    if not staff:
        if role != "student" or _seat_discipline(rows, patient.course_id, role) != referral.to_discipline.code:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the receiving discipline or an instructor can answer this referral.")
        if referral.created_by_id == user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can't accept a referral you wrote.")
    referral.status = body.status
    referral.response_note = (body.note or "").strip() or referral.response_note
    referral.responded_by_id = user.id
    referral.responded_at = datetime.now(timezone.utc)
    await log_event(
        db,
        action="referral.update",
        entity_type="patient",
        entity_id=str(patient.id),
        actor_user_id=user.id,
        course_id=patient.course_id,
        ip_address=_ip(request),
        detail=f"{referral.to_discipline.code} → {body.status}",
    )
    await db.commit()
    await db.refresh(referral, attribute_names=["responded_by"])
    return referral_out(referral, patient)
