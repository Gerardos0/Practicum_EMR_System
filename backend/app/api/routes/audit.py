import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import or_, select
from app.api.deps import CurrentUser, DbSession
from app.models.audit import AuditEvent
from app.models.clinical import ClinicalNote, MedicationAdministration
from app.models.user import User
from app.schemas.clinical import AuditOut
from app.services.access import full_name, memberships_for, require, require_course, require_held_role
from app.services.charts import ensure_visible, load_patient

router = APIRouter(prefix="/audit", tags=["audit"])


async def _events_for_patient(db: DbSession, patient_id: uuid.UUID, before: int | None, limit: int) -> list[AuditEvent]:
    note_ids = [str(item) for item in (await db.scalars(select(ClinicalNote.id).where(ClinicalNote.patient_id == patient_id))).all()]
    administration_ids = [
        str(item)
        for item in (
            await db.scalars(select(MedicationAdministration.id).where(MedicationAdministration.patient_id == patient_id))
        ).all()
    ]
    matched = [((AuditEvent.entity_type == "patient") & (AuditEvent.entity_id == str(patient_id)))]
    if note_ids:
        matched.append((AuditEvent.entity_type == "note") & (AuditEvent.entity_id.in_(note_ids)))
    if administration_ids:
        matched.append((AuditEvent.entity_type == "medication_administration") & (AuditEvent.entity_id.in_(administration_ids)))
    statement = select(AuditEvent).where(or_(*matched)).order_by(AuditEvent.id.desc()).limit(limit)
    if before is not None:
        statement = statement.where(AuditEvent.id < before)
    return list((await db.scalars(statement)).all())


def _uuid(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


async def _record_labels(db: DbSession, events: list[AuditEvent]) -> dict:
    """Readable names for patient, note and dose records, so the log shows "Ortiz, Carmen" and not an id."""
    from app.models.clinical import Patient

    wanted = {"patient": set(), "note": set(), "medication_administration": set()}
    for event in events:
        key = _uuid(event.entity_id)
        if key is not None and event.entity_type in wanted:
            wanted[event.entity_type].add(key)
    note_patient = {}
    if wanted["note"]:
        note_patient = dict((await db.execute(select(ClinicalNote.id, ClinicalNote.patient_id).where(ClinicalNote.id.in_(wanted["note"])))).all())
    dose_patient = {}
    if wanted["medication_administration"]:
        dose_patient = dict(
            (
                await db.execute(
                    select(MedicationAdministration.id, MedicationAdministration.patient_id).where(
                        MedicationAdministration.id.in_(wanted["medication_administration"])
                    )
                )
            ).all()
        )
    patient_ids = wanted["patient"] | set(note_patient.values()) | set(dose_patient.values())
    names = {}
    if patient_ids:
        rows = (await db.execute(select(Patient.id, Patient.last_name, Patient.first_name).where(Patient.id.in_(patient_ids)))).all()
        names = {pid: f"{last}, {first}" for pid, last, first in rows}
    labels = {}
    for pid in wanted["patient"]:
        if pid in names:
            labels[("patient", str(pid))] = names[pid]
    for nid, pid in note_patient.items():
        if pid in names:
            labels[("note", str(nid))] = f"Note for {names[pid]}"
    for did, pid in dose_patient.items():
        if pid in names:
            labels[("medication_administration", str(did))] = f"Dose for {names[pid]}"
    return labels


@router.get("", response_model=list[AuditOut], response_model_exclude_none=True)
async def list_audit(
    db: DbSession,
    user: CurrentUser,
    role: Annotated[str, Query()],
    course_id: Annotated[uuid.UUID | None, Query()] = None,
    patient_id: Annotated[uuid.UUID | None, Query()] = None,
    before: Annotated[int | None, Query(description="Return events older than this event id (paging).")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
):
    """Newest first. Page back with ``before`` set to the last id you received (B-20)."""
    rows = await memberships_for(db, user.id)
    if patient_id is not None:
        require(role, "audit:view", "Your role can't view the audit log.")
        patient = await load_patient(db, patient_id)
        await ensure_visible(db, patient, user, role, rows, request_ip=None)
        if course_id is not None and course_id != patient.course_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This patient isn't in that class.")
        events = await _events_for_patient(db, patient.id, before, limit)
    else:
        student_self = role == "student"
        if student_self:
            if course_id is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a course to view your activity.")
            require_course(role, course_id, user, rows)
        else:
            require(role, "audit:view", "Your role can't view the audit log.")
        if course_id is None:
            if role != "admin":
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a course to view its activity.")
            require_held_role(user, role, rows)
        else:
            require_course(role, course_id, user, rows)
        # Ids grow with time, so they order events and make a stable paging cursor.
        statement = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
        if before is not None:
            statement = statement.where(AuditEvent.id < before)
        if course_id is not None:
            statement = statement.where(AuditEvent.course_id == course_id)
        if student_self:
            statement = statement.where(AuditEvent.actor_user_id == user.id)
        events = list((await db.scalars(statement)).all())
    records = await _record_labels(db, events)
    payload = []
    for event in events:
        actor = await db.get(User, event.actor_user_id) if event.actor_user_id else None
        entity = event.entity_type if not event.entity_id else f"{event.entity_type}/{event.entity_id}"
        detail = (event.details or {}).get("detail")
        payload.append(
            {
                "id": str(event.id),
                "timestamp": event.occurred_at,
                "actor_id": str(event.actor_user_id) if event.actor_user_id else "",
                "actor_name": full_name(actor) if actor else "Unknown",
                "action": event.action,
                "entity": entity,
                "record": records.get((event.entity_type, event.entity_id)),
                "result": event.result,
                "detail": detail,
            }
        )
    return payload
