"""Student chart updates, simulated bed assignment, and medication administration."""

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clinical_sections import ALLERGY_CATEGORIES, LUNG_SOUND_FINDINGS, LUNG_SOUND_LOCATIONS, locks_or_default
from app.models.clinical import (
    Allergy,
    ChartSession,
    ClinicalOrder,
    Course,
    LabResult,
    Immunization,
    LungSound,
    Medication,
    MedicationAdministration,
    MedicationOrder,
    Patient,
    Problem,
    TherapyRecord,
    Vital,
    current_encounter,
)
from app.services.course_track import PHARMACY, course_track
from app.models.user import User
from app.services.access import can, full_name
from app.services.audit import log_event
from app.services.charts import ensure_student_may_chart, utcnow
from app.services.dose_check import check_dose
from app.services.med_safety import allergy_flags, duplicate_flags
from app.services.guardrails import guardrail_mode


def _locked(patient: Patient, section: str) -> bool:
    return bool(locks_or_default(patient.section_locks).get(section, True))


def _can_edit_section(role: str, patient: Patient, section: str) -> bool:
    if can(role, "case:author") or can(role, "patient:update_status"):
        return True
    if role == "student" and not _locked(patient, section):
        return True
    return False


def _deny(section: str) -> None:
    raise HTTPException(status.HTTP_403_FORBIDDEN, f"This case locks the {section.replace('_', ' ')} section.")


def _require_section(role: str, patient: Patient, actor: User, section: str) -> None:
    ensure_student_may_chart(patient, actor, role)
    if not _can_edit_section(role, patient, section):
        _deny(section)


async def add_allergy(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "allergies")
    category = body.get("category") or "medication"
    if category not in ALLERGY_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Allergy category must be medication, food, or environmental.")
    substance = (body.get("substance") or "").strip()
    if not substance:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the allergen.")
    patient.allergies.append(
        Allergy(
            substance=substance,
            reaction=(body.get("reaction") or "").strip() or None,
            severity=(body.get("severity") or "").strip() or None,
            category=category,
        )
    )
    await _touch(db, patient, actor, ip, "allergy.add", substance)


async def update_allergy(db, patient: Patient, actor: User, role: str, allergy_id: uuid.UUID, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "allergies")
    row = _find(patient.allergies, allergy_id, "Allergy")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That allergy was marked entered in error. Add it again instead.")
    if "substance" in body:
        row.substance = (body.get("substance") or "").strip() or row.substance
    if "reaction" in body:
        row.reaction = (body.get("reaction") or "").strip() or None
    if "severity" in body:
        row.severity = (body.get("severity") or "").strip() or None
    if body.get("category") in ALLERGY_CATEGORIES:
        row.category = body["category"]
    await _touch(db, patient, actor, ip, "allergy.update", row.substance)


async def delete_allergy(db, patient: Patient, actor: User, role: str, allergy_id: uuid.UUID, ip: str | None) -> None:
    _require_section(role, patient, actor, "allergies")
    row = _find(patient.allergies, allergy_id, "Allergy")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That allergy was already marked entered in error.")
    # Kept in the chart, hidden from the allergy list and alerts (B-15).
    row.status = "entered_in_error"
    await _touch(db, patient, actor, ip, "allergy.entered_in_error", row.substance)


def _names(body: dict, fallback: str = "") -> tuple[str, str | None, list[str]]:
    generic = (body.get("generic_name") or "").strip() or None
    brands = [str(item).strip() for item in (body.get("brand_names") or []) if str(item).strip()]
    rxcui = (body.get("rxcui") or "").strip() or None
    return generic or fallback, rxcui, brands


async def _dose_flags(
    db,
    patient: Patient,
    role: str,
    dose: str,
    drug_name: str,
    body: dict,
    *,
    names: list[str | None] | None = None,
    exclude_id: uuid.UUID | None = None,
) -> list[dict]:
    if body.get("clear_flags") and can(role, "note:cosign"):
        await log_event(
            db,
            action="medication.flag_cleared",
            entity_type="patient",
            entity_id=str(patient.id),
            actor_user_id=body.get("_actor_id"),
            course_id=patient.course_id,
            detail=drug_name,
        )
        return []
    mode = await guardrail_mode(db, patient.course_id)
    flags = [] if mode == "off" else check_dose(dose, drug_name)
    if mode != "off":
        # FR-26: alerts a real EMR raises on entry. The course's guardrail mode decides whether a
        # student must acknowledge them, and "off" keeps planted allergy traps hidden.
        drug_names = names or [drug_name]
        others = [row for row in patient.medications if row.id != exclude_id]
        flags += allergy_flags(drug_names, patient.recorded_allergies) + duplicate_flags(drug_names, others)
    if role == "student" and flags:
        acknowledged = set(body.get("acknowledged_flags") or [])
        if mode == "block":
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, flags[0]["message"])
        if mode == "acknowledge" and any(flag["code"] not in acknowledged for flag in flags):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Confirm the medication warnings before saving.")
    return flags


async def add_medication(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "medications")
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the medication.")
    generic, rxcui, brands = _names(body, name)
    dose = (body.get("dose") or "").strip()
    flags = await _dose_flags(
        db, patient, role, dose, generic or name, {**body, "_actor_id": actor.id},
        names=[name, generic, *brands],
    )
    is_compound = bool(body.get("is_compound"))
    patient.medications.append(
        Medication(
            name=name,
            dose=dose,
            route=(body.get("route") or "").strip(),
            frequency=(body.get("frequency") or "").strip(),
            indication=(body.get("indication") or "").strip() or None,
            adherence=(body.get("adherence") or "").strip() or None,
            access_cost=(body.get("access_cost") or "").strip() or None,
            prescribed=bool(body.get("prescribed")),
            is_compound=is_compound,
            compound_ingredients=(body.get("compound_ingredients") or "").strip() or None if is_compound else None,
            compound_vehicle=(body.get("compound_vehicle") or "").strip() or None if is_compound else None,
            compound_reason=(body.get("compound_reason") or "").strip() or None if is_compound else None,
            status="active",
            rxcui=rxcui,
            generic_name=generic if generic != name else (body.get("generic_name") or "").strip() or None,
            brand_names=brands,
            flags=flags,
        )
    )
    await _touch(db, patient, actor, ip, "medication.add", name)


async def update_medication(db, patient: Patient, actor: User, role: str, medication_id: uuid.UUID, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "medications")
    row = _find(patient.medications, medication_id, "Medication")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That medication was removed as a mistake.")
    for field in ("name", "dose", "route", "frequency", "indication", "adherence", "access_cost"):
        if field in body:
            value = (body.get(field) or "").strip()
            setattr(row, field, value or None if field in {"indication", "adherence", "access_cost"} else value)
    if "prescribed" in body:
        row.prescribed = bool(body["prescribed"])
    if "is_compound" in body:
        row.is_compound = bool(body["is_compound"])
    if "compound_ingredients" in body or "is_compound" in body:
        row.compound_ingredients = (
            (body.get("compound_ingredients") or "").strip() or None if row.is_compound else None
        )
    if "compound_vehicle" in body or "is_compound" in body:
        row.compound_vehicle = (body.get("compound_vehicle") or "").strip() or None if row.is_compound else None
    if "compound_reason" in body or "is_compound" in body:
        row.compound_reason = (body.get("compound_reason") or "").strip() or None if row.is_compound else None
    if "rxcui" in body:
        row.rxcui = (body.get("rxcui") or "").strip() or None
    if "generic_name" in body:
        row.generic_name = (body.get("generic_name") or "").strip() or None
    if isinstance(body.get("brand_names"), list):
        row.brand_names = [str(item).strip() for item in body["brand_names"] if str(item).strip()]
    drug = row.generic_name or row.name
    row.flags = await _dose_flags(
        db, patient, role, row.dose or "", drug, {**body, "_actor_id": actor.id},
        names=[row.name, row.generic_name, *(row.brand_names or [])],
        exclude_id=row.id,
    )
    await _touch(db, patient, actor, ip, "medication.update", row.name)


async def discontinue_medication(db, patient: Patient, actor: User, role: str, medication_id: uuid.UUID, ip: str | None) -> None:
    _require_section(role, patient, actor, "medications")
    row = _find(patient.medications, medication_id, "Medication")
    if row.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only an active medication can be discontinued.")
    row.status = "discontinued"
    row.discontinued_at = utcnow()
    await _touch(db, patient, actor, ip, "medication.discontinue", row.name)


async def delete_medication(db, patient: Patient, actor: User, role: str, medication_id: uuid.UUID, reason: str | None, ip: str | None) -> None:
    _require_section(role, patient, actor, "medications")
    if reason != "entered_in_error":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Discontinued medications stay on the chart. Delete is only for a medication entered by mistake.",
        )
    row = _find(patient.medications, medication_id, "Medication")
    row.status = "entered_in_error"
    await _touch(db, patient, actor, ip, "medication.delete", row.name)


async def _simulation_nurse(db, patient: Patient, actor: User, role: str) -> None:
    from app.services.simulation import station_for

    if patient.simulation_phase == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "This simulation note is closed.")
    if can(role, "case:author") or can(role, "patient:update_status"):
        return
    if await station_for(db, patient.id, actor.id) != "nurse":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the assigned nurse records vitals in a simulation.")


async def add_vital(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    if patient.mode == "simulation":
        await _simulation_nurse(db, patient, actor, role)
    else:
        _require_section(role, patient, actor, "vitals")
    label = (body.get("label") or "").strip()
    value = (body.get("value") or "").strip()
    if not label or not value:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A vital needs a label and a value.")
    visit = current_encounter(patient)
    patient.vitals.append(
        Vital(
            label=label,
            value=value,
            recorded_at=utcnow(),
            recorded_by_name=full_name(actor),
            status="recorded",
            encounter_id=visit.id if visit else None,
        )
    )
    if patient.mode == "simulation" and patient.simulation_phase == "waiting_vitals":
        patient.simulation_phase = "ready"
        from app.services.simulation import advance_simulation_encounter
        advance_simulation_encounter(patient, "In progress")
    await _touch(db, patient, actor, ip, "vital.add", f"{label} {value}")


async def mark_vital_entered_in_error(db, patient: Patient, actor: User, role: str, vital_id: uuid.UUID, ip: str | None) -> None:
    if patient.mode == "simulation":
        await _simulation_nurse(db, patient, actor, role)
    else:
        _require_section(role, patient, actor, "vitals")
    row = _find(patient.vitals, vital_id, "Vital")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That vital was already marked entered in error.")
    row.status = "entered_in_error"
    await _touch(db, patient, actor, ip, "vital.entered_in_error", f"{row.label} {row.value}")


async def add_lung_sound(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    if patient.mode == "simulation":
        await _simulation_nurse(db, patient, actor, role)
    else:
        _require_section(role, patient, actor, "lung_sounds")
    location = (body.get("location") or "").strip().upper()
    finding = (body.get("finding") or "").strip().lower()
    if location not in LUNG_SOUND_LOCATIONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Use a lung location like RUL, RML, RLL, LUL, or LLL.")
    if finding not in LUNG_SOUND_FINDINGS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Use a lung finding like clear, crackles, wheeze, diminished, rhonchi, or other.")
    visit = current_encounter(patient)
    patient.lung_sounds.append(
        LungSound(
            location=location,
            finding=finding,
            notes=(body.get("notes") or "").strip() or None,
            recorded_at=utcnow(),
            recorded_by_name=full_name(actor),
            status="recorded",
            encounter_id=visit.id if visit else None,
        )
    )
    if patient.mode == "simulation" and patient.simulation_phase == "waiting_vitals":
        patient.simulation_phase = "ready"
        from app.services.simulation import advance_simulation_encounter
        advance_simulation_encounter(patient, "In progress")
    await _touch(db, patient, actor, ip, "lung_sound.add", f"{location} {finding}")


async def mark_lung_sound_entered_in_error(
    db, patient: Patient, actor: User, role: str, lung_sound_id: uuid.UUID, ip: str | None
) -> None:
    if patient.mode == "simulation":
        await _simulation_nurse(db, patient, actor, role)
    else:
        _require_section(role, patient, actor, "lung_sounds")
    row = _find(patient.lung_sounds, lung_sound_id, "Lung sound")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That lung sound was already marked entered in error.")
    row.status = "entered_in_error"
    await _touch(db, patient, actor, ip, "lung_sound.entered_in_error", f"{row.location} {row.finding}")


async def add_immunization(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "immunizations")
    vaccine = (body.get("vaccine") or "").strip()
    if not vaccine:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the vaccine.")
    given = body.get("administered_on")
    if given and given > utcnow().date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The date given can't be in the future.")
    patient.immunizations.append(
        Immunization(
            vaccine=vaccine,
            administered_on=given,
            dose=(body.get("dose") or "").strip() or None,
            notes=(body.get("notes") or "").strip() or None,
            recorded_by_name=full_name(actor),
            status="recorded",
        )
    )
    await _touch(db, patient, actor, ip, "immunization.add", vaccine)


async def mark_immunization_entered_in_error(
    db, patient: Patient, actor: User, role: str, immunization_id: uuid.UUID, ip: str | None
) -> None:
    _require_section(role, patient, actor, "immunizations")
    row = _find(patient.immunizations, immunization_id, "Immunization")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That immunization was already marked entered in error.")
    row.status = "entered_in_error"
    await _touch(db, patient, actor, ip, "immunization.entered_in_error", row.vaccine)


# ---- Rehab flowsheet (physical therapy) -------------------------------------------------------------

MEASURE_CATEGORIES = ("rom", "mmt", "special_test", "outcome", "pain", "balance", "gait", "other")
TREATMENT_CATEGORIES = (
    "therapeutic_exercise", "neuromuscular_reeducation", "manual_therapy", "gait_training",
    "therapeutic_activity", "modality", "education", "other",
)
GOAL_TERMS = ("short", "long")
GOAL_PROGRESS = ("not_started", "progressing", "met", "not_met", "discontinued")
SIDES = ("left", "right", "bilateral")


def _clean(value, limit: int) -> str | None:
    text = (str(value) if value is not None else "").strip()
    return text[:limit] or None


def _snake(key: str) -> str:
    return "".join(f"_{ch.lower()}" if ch.isupper() else ch for ch in key)


def _therapy_details(kind: str, body: dict, previous: dict | None = None) -> dict:
    """Validate the kind-specific fields. Keys may arrive camelCase from the browser; they are stored snake_case."""
    raw = dict(previous or {})
    raw.update({_snake(key): value for key, value in (body.get("details") or {}).items() if value is not None})
    if kind == "goal":
        term = raw.get("term") or "short"
        if term not in GOAL_TERMS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A goal is short-term or long-term.")
        progress = raw.get("progress") or "not_started"
        if progress not in GOAL_PROGRESS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown goal progress.")
        target_date = raw.get("target_date")
        if target_date:
            try:
                datetime.fromisoformat(str(target_date))
            except ValueError as err:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Target date must be a date.") from err
        return {
            "term": term, "progress": progress,
            "baseline": _clean(raw.get("baseline"), 200), "target": _clean(raw.get("target"), 200),
            "target_date": str(target_date)[:10] if target_date else None,
        }
    if kind == "treatment":
        try:
            minutes = int(raw.get("minutes") or 0)
        except (TypeError, ValueError) as err:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Minutes must be a whole number.") from err
        if minutes < 0 or minutes > 240:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Minutes must be between 0 and 240.")
        return {"minutes": minutes, "timed": bool(raw.get("timed", True))}
    if kind == "plan":
        try:
            weeks = int(raw["duration_weeks"]) if raw.get("duration_weeks") not in (None, "") else None
        except (TypeError, ValueError) as err:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Duration must be a number of weeks.") from err
        return {
            "frequency": _clean(raw.get("frequency"), 80), "duration_weeks": weeks,
            "prognosis": _clean(raw.get("prognosis"), 40), "interventions": _clean(raw.get("interventions"), 2000),
        }
    return {}


async def add_therapy_record(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    """Add a row to the rehab flowsheet. A new plan of care replaces the previous one (kept as history)."""
    _require_section(role, patient, actor, "therapy")
    kind = body.get("kind")
    label = (body.get("label") or "").strip()
    category = body.get("category") or None
    if kind == "plan":
        label = label or "Plan of care"
    if not label:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name what you're recording.")
    if kind == "measure" and category not in MEASURE_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pick the kind of test or measure.")
    if kind == "treatment" and category not in TREATMENT_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pick the kind of intervention.")
    if kind == "measure" and not (body.get("value") or "").strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Record the result.")
    side = body.get("side") or None
    if side is not None and side not in SIDES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Side is left, right, or bilateral.")
    details = _therapy_details(kind, body)
    if kind == "plan":
        for row in patient.therapy_records:
            if row.kind == "plan" and row.status == "recorded":
                row.status = "superseded"
    visit = current_encounter(patient)
    patient.therapy_records.append(
        TherapyRecord(
            encounter_id=visit.id if visit else None,
            kind=kind,
            category=category if kind in {"measure", "treatment"} else None,
            label=label[:200],
            side=side if kind == "measure" else None,
            value=_clean(body.get("value"), 120) if kind == "measure" else None,
            unit=_clean(body.get("unit"), 40) if kind == "measure" else None,
            details=details,
            notes=_clean(body.get("notes"), 4000),
            recorded_at=utcnow(),
            recorded_by_name=full_name(actor),
            status="recorded",
        )
    )
    await _touch(db, patient, actor, ip, f"therapy.{kind}.add", label[:120])


async def update_therapy_goal(
    db, patient: Patient, actor: User, role: str, record_id: uuid.UUID, body: dict, ip: str | None
) -> None:
    """Goals are the one flowsheet row that changes over an episode: progress and wording get updated."""
    _require_section(role, patient, actor, "therapy")
    row = _find(patient.therapy_records, record_id, "Flowsheet entry")
    if row.kind != "goal":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only goals can be updated. Record a new measure instead.")
    if row.status != "recorded":
        raise HTTPException(status.HTTP_409_CONFLICT, "That goal was marked entered in error.")
    if body.get("label") is not None:
        label = str(body["label"]).strip()
        if not label:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A goal needs wording.")
        row.label = label[:200]
    row.details = _therapy_details("goal", body, row.details)
    if body.get("notes") is not None:
        row.notes = _clean(body.get("notes"), 4000)
    await _touch(db, patient, actor, ip, "therapy.goal.update", f"{row.label[:100]} · {row.details.get('progress')}")


async def mark_therapy_entered_in_error(
    db, patient: Patient, actor: User, role: str, record_id: uuid.UUID, ip: str | None
) -> None:
    _require_section(role, patient, actor, "therapy")
    row = _find(patient.therapy_records, record_id, "Flowsheet entry")
    if row.status == "entered_in_error":
        raise HTTPException(status.HTTP_409_CONFLICT, "That entry was already marked entered in error.")
    row.status = "entered_in_error"
    await _touch(db, patient, actor, ip, f"therapy.{row.kind}.entered_in_error", row.label[:120])


# ---- Medication history (pharmacy) ----------------------------------------------------------------

RECONCILE_STATUSES = ("taking_as_prescribed", "taking_differently", "not_taking", "stopped")


async def reconcile_medication(
    db, patient: Patient, actor: User, role: str, medication_id: uuid.UUID, body: dict, ip: str | None
) -> None:
    """Record what the patient reports about one medication. It documents, it doesn't change the order."""
    ensure_student_may_chart(patient, actor, role)
    if role != "student" and not (can(role, "patient:update_status") or can(role, "case:author")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't document a medication history.")
    med = _find(patient.medications, medication_id, "Medication")
    choice = body.get("status")
    if choice not in RECONCILE_STATUSES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose what the patient reports for this medication.")
    note = _clean(body.get("note"), 1000)
    if choice != "taking_as_prescribed" and not note:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Say how they take it, or why they stopped.")
    med.reconcile_status = choice
    med.reconcile_note = note
    med.reconciled_at = utcnow()
    med.reconciled_by_name = full_name(actor)
    await _touch(db, patient, actor, ip, "medication.reconcile", f"{med.name} · {choice.replace('_', ' ')}")


async def add_lab(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "labs")
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the lab test.")
    collected = body.get("collected_at")
    if not collected:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A lab needs the date it was collected.")
    visit = current_encounter(patient)
    patient.labs.append(
        LabResult(
            name=name,
            value=(body.get("value") or "").strip(),
            unit=(body.get("unit") or "").strip(),
            reference_range=(body.get("reference_range") or "").strip(),
            flag=(body.get("flag") or "").strip() or None,
            collected_at=collected,
            encounter_id=visit.id if visit else None,
        )
    )
    await _touch(db, patient, actor, ip, "lab.add", name)


async def add_problem(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    _require_section(role, patient, actor, "diagnoses")
    description = (body.get("description") or "").strip()
    if not description:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the diagnosis.")
    patient.problems.append(
        Problem(
            code=(body.get("code") or "").strip() or None,
            description=description,
            since=(body.get("since") or "").strip() or None,
        )
    )
    await _touch(db, patient, actor, ip, "diagnosis.add", description)


async def set_history(db, patient: Patient, actor: User, role: str, section: str, value: str, ip: str | None) -> None:
    if section not in {"medical_history", "surgical_history", "chief_complaint"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "That section can't be edited here.")
    _require_section(role, patient, actor, section)
    text = value.strip()
    if section == "medical_history":
        patient.past_medical_history = text
    elif section == "surgical_history":
        patient.surgical_history = text
    else:
        patient.chief_complaint = text
        visit = current_encounter(patient)
        if visit is not None:
            visit.chief_complaint = text
    await _touch(db, patient, actor, ip, f"{section}.update", "")


async def set_placement(db, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> None:
    if not (can(role, "patient:update_status") or can(role, "case:author")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an instructor assigns a simulated bed.")
    patient.unit = (body.get("unit") or "").strip() or None
    patient.room = (body.get("room") or "").strip() or None
    patient.bed = (body.get("bed") or "").strip() or None
    visit = current_encounter(patient)
    if visit is not None:
        visit.unit = patient.unit
        visit.room = patient.room
        visit.bed = patient.bed
    await _touch(db, patient, actor, ip, "placement.update", " ".join(part for part in (patient.unit, patient.room, patient.bed) if part))


async def administer_medication(db, patient: Patient, actor: User, role: str, medication_id: uuid.UUID, dose: str, ip: str | None) -> None:
    if role != "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Students record administration. An instructor reviews it afterward.")
    ensure_student_may_chart(patient, actor, role)
    if patient.care_setting != "Inpatient":
        raise HTTPException(status.HTTP_409_CONFLICT, "Medication administration is recorded for inpatient scenarios.")
    row = _find(patient.medications, medication_id, "Medication")
    if row.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only an active medication can be administered.")
    given = dose.strip() or row.dose
    db.add(
        MedicationAdministration(
            medication_id=row.id,
            patient_id=patient.id,
            student_id=actor.id,
            dose_given=given,
            administered_at=utcnow(),
            review_status="pending_review",
        )
    )
    await _touch(db, patient, actor, ip, "medication.administer", f"{row.name} {given}")


async def review_administration(db, row: MedicationAdministration, reviewer: User, role: str, decision: str, comment: str, ip: str | None, course_id) -> None:
    if not can(role, "note:cosign"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't review medication administration.")
    if decision not in {"accepted", "needs_follow_up"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Mark the administration accepted or needs follow-up.")
    if row.review_status != "pending_review":
        raise HTTPException(status.HTTP_409_CONFLICT, "This administration was already reviewed.")
    row.review_status = decision
    row.review_comment = comment.strip() or None
    row.reviewed_by_id = reviewer.id
    row.reviewed_at = utcnow()
    await log_event(
        db,
        action="medication.administration_review",
        entity_type="medication_administration",
        entity_id=str(row.id),
        actor_user_id=reviewer.id,
        course_id=course_id,
        ip_address=ip,
        detail=decision,
    )


async def _can_verify_orders(db, patient: Patient, actor: User, role: str) -> bool:
    if can(role, "note:cosign") or can(role, "case:author"):
        return True
    if patient.mode == "simulation":
        from app.services.simulation import station_for

        return await station_for(db, patient.id, actor.id) == "pharmacist"
    return False


async def submit_medication_order(
    db, patient: Patient, actor: User, role: str, medication_id: uuid.UUID, quantity: str | None, ip: str | None
) -> MedicationOrder:
    if patient.mode == "simulation":
        from app.services.simulation import station_for

        station = await station_for(db, patient.id, actor.id)
        if station not in {"nurse", "pharmacist", "provider"} and not can(role, "case:author"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a simulation station can submit a fill for verification.")
    else:
        ensure_student_may_chart(patient, actor, role)
        if not (_can_edit_section(role, patient, "medications") or can(role, "case:author")):
            _deny("medications")
    med = _find(patient.medications, medication_id, "Medication")
    if med.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only an active medication can be submitted for verification.")
    pending = await db.scalar(
        select(MedicationOrder.id).where(
            MedicationOrder.patient_id == patient.id,
            MedicationOrder.medication_id == med.id,
            MedicationOrder.status == "pending_verify",
        )
    )
    if pending is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "That medication already has a fill waiting for verification.")
    order = MedicationOrder(
        patient_id=patient.id,
        medication_id=med.id,
        name=med.name,
        dose=med.dose,
        route=med.route,
        frequency=med.frequency,
        quantity=(quantity or "").strip() or None,
        status="pending_verify",
        submitted_by_id=actor.id,
        submitted_at=utcnow(),
    )
    db.add(order)
    await db.flush()
    await _touch(db, patient, actor, ip, "medication_order.submit", f"{med.name} pending verify")
    return order


async def review_medication_order(
    db,
    order: MedicationOrder,
    reviewer: User,
    role: str,
    decision: str,
    comment: str,
    ip: str | None,
    patient: Patient,
) -> MedicationOrder:
    if decision == "resubmit":
        if patient.mode != "simulation":
            ensure_student_may_chart(patient, reviewer, role)
        if order.status != "held":
            raise HTTPException(status.HTTP_409_CONFLICT, "Only a held fill can be resubmitted.")
        if patient.mode != "simulation":
            ensure_student_may_chart(patient, reviewer, role)
        if not (
            order.submitted_by_id == reviewer.id
            or _can_edit_section(role, patient, "medications")
            or can(role, "case:author")
        ):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can't resubmit this fill.")
        order.status = "pending_verify"
        order.review_comment = comment.strip() or order.review_comment
        order.reviewed_by_id = None
        order.reviewed_at = None
        await _touch(db, patient, reviewer, ip, "medication_order.resubmit", order.name)
        return order

    if not await _can_verify_orders(db, patient, reviewer, role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't verify medication fills.")
    if decision == "verify":
        if order.status != "pending_verify":
            raise HTTPException(status.HTTP_409_CONFLICT, "Only a pending fill can be verified.")
        order.status = "verified"
    elif decision == "hold":
        if order.status != "pending_verify":
            raise HTTPException(status.HTTP_409_CONFLICT, "Only a pending fill can be held.")
        order.status = "held"
    elif decision == "release":
        if order.status != "verified":
            raise HTTPException(status.HTTP_409_CONFLICT, "Verify the fill before releasing it.")
        order.status = "released"
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Use verify, hold, release, or resubmit.")
    order.review_comment = comment.strip() or None
    order.reviewed_by_id = reviewer.id
    order.reviewed_at = utcnow()
    await log_event(
        db,
        action=f"medication_order.{decision}",
        entity_type="medication_order",
        entity_id=str(order.id),
        actor_user_id=reviewer.id,
        course_id=patient.course_id,
        ip_address=ip,
        detail=f"{order.name} → {order.status}",
    )
    return order


async def _require_pharmacy_orders(db: AsyncSession, patient: Patient, actor: User, role: str) -> None:
    ensure_student_may_chart(patient, actor, role)
    if role != "student" and not (can(role, "case:author") or can(role, "patient:update_status") or can(role, "note:cosign")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't enter orders.")
    course = await db.get(Course, patient.course_id)
    if course_track(course) != PHARMACY:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Lab and procedure orders belong to the pharmacy course.")


def _clean_order_text(value: str | None, limit: int) -> str | None:
    text = (value or "").strip()
    return text[:limit] or None


async def create_clinical_order(db: AsyncSession, patient: Patient, actor: User, role: str, body: dict, ip: str | None) -> ClinicalOrder:
    await _require_pharmacy_orders(db, patient, actor, role)
    kind = body.get("kind")
    if kind not in {"lab", "procedure"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a lab or a procedure.")
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the order.")
    priority = body.get("priority") or "routine"
    if priority not in {"routine", "stat"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Priority is routine or STAT.")
    visit = current_encounter(patient)
    order = ClinicalOrder(
        patient_id=patient.id,
        encounter_id=visit.id if visit else None,
        kind=kind,
        name=name[:120],
        priority=priority,
        specimen=_clean_order_text(body.get("specimen"), 80) if kind == "lab" else None,
        instructions=_clean_order_text(body.get("instructions"), 2000),
        status="ordered",
        ordered_by_id=actor.id,
        ordered_by_name=full_name(actor),
        ordered_at=utcnow(),
    )
    db.add(order)
    await db.flush()
    label = "Lab" if kind == "lab" else "Procedure"
    await _touch(db, patient, actor, ip, "clinical_order.create", f"{label}: {order.name}")
    return order


async def update_clinical_order(
    db: AsyncSession, patient: Patient, actor: User, role: str, order_id: uuid.UUID, body: dict, ip: str | None
) -> ClinicalOrder:
    await _require_pharmacy_orders(db, patient, actor, role)
    order = await db.get(ClinicalOrder, order_id)
    if order is None or order.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found on this chart.")
    if order.status == "cancelled":
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is cancelled.")
    if order.status == "resulted":
        raise HTTPException(status.HTTP_409_CONFLICT, "This order has a result. Correct the lab result instead.")
    if "name" in body and body.get("name") is not None:
        name = (body.get("name") or "").strip()
        if not name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the order.")
        order.name = name[:120]
    if body.get("priority") in {"routine", "stat"}:
        order.priority = body["priority"]
    if order.kind == "lab" and "specimen" in body:
        order.specimen = _clean_order_text(body.get("specimen"), 80)
    if "instructions" in body:
        order.instructions = _clean_order_text(body.get("instructions"), 2000)
    if body.get("status") == "cancelled":
        order.status = "cancelled"
    elif body.get("status") not in {None, "ordered"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "An order can stay ordered or be cancelled.")
    order.updated_at = utcnow()
    await _touch(db, patient, actor, ip, "clinical_order.update", f"{order.name} → {order.status}")
    return order


async def result_lab_order(
    db: AsyncSession, patient: Patient, actor: User, role: str, order_id: uuid.UUID, body: dict, ip: str | None
) -> ClinicalOrder:
    """FR-29: report a result back on a lab order. The result lands in the Labs list, linked to its order."""
    ensure_student_may_chart(patient, actor, role)
    if not _can_edit_section(role, patient, "labs"):
        _deny("labs")
    order = await db.get(ClinicalOrder, order_id)
    if order is None or order.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found on this chart.")
    if order.kind != "lab":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only lab orders return results here.")
    if order.status == "cancelled":
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is cancelled.")
    collected = body["collected_at"]
    if collected > utcnow().date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The collection date can't be in the future.")
    name = (body.get("name") or "").strip() or order.name
    patient.labs.append(
        LabResult(
            name=name[:120],
            value=body["value"].strip(),
            unit=(body.get("unit") or "").strip(),
            reference_range=(body.get("reference_range") or "").strip(),
            flag=(body.get("flag") or "").strip() or None,
            collected_at=collected,
            encounter_id=order.encounter_id,
            order_id=order.id,
        )
    )
    if body.get("final", True):
        order.status = "resulted"
        order.resulted_at = utcnow()
        order.resulted_by_name = full_name(actor)
    order.updated_at = utcnow()
    await _touch(db, patient, actor, ip, "clinical_order.result", f"{order.name}: {name} {body['value'].strip()}")
    return order


def clinical_order_out(order: ClinicalOrder) -> dict:
    return {
        "id": str(order.id),
        "patient_id": str(order.patient_id),
        "encounter_id": str(order.encounter_id) if order.encounter_id else None,
        "kind": order.kind,
        "name": order.name,
        "priority": order.priority,
        "specimen": order.specimen,
        "instructions": order.instructions,
        "status": order.status,
        "ordered_by_name": order.ordered_by_name,
        "ordered_at": order.ordered_at,
        "updated_at": order.updated_at,
        "resulted_at": order.resulted_at,
        "resulted_by_name": order.resulted_by_name,
    }


def medication_order_out(order: MedicationOrder) -> dict:
    from app.services.sig import medication_sig

    med = order.medication
    return {
        "id": str(order.id),
        "medication_id": str(order.medication_id),
        "name": order.name,
        "dose": order.dose,
        "route": order.route,
        "frequency": order.frequency,
        "sig": medication_sig(order.dose, order.route, order.frequency),
        "quantity": order.quantity,
        "status": order.status,
        "submitted_by_name": full_name(order.submitted_by) if order.submitted_by else "",
        "submitted_at": order.submitted_at,
        "reviewed_by_name": full_name(order.reviewed_by) if order.reviewed_by else None,
        "reviewed_at": order.reviewed_at,
        "review_comment": order.review_comment,
        "is_compound": bool(med.is_compound) if med else False,
    }


async def record_presence(db, patient: Patient, user: User, ip: str | None, *, active: bool) -> None:
    if not active:
        return
    now = utcnow()
    latest = await db.scalar(
        select(ChartSession)
        .where(ChartSession.user_id == user.id, ChartSession.patient_id == patient.id)
        .order_by(ChartSession.last_seen_at.desc())
        .limit(1)
    )
    if latest is not None and (now - _aware(latest.last_seen_at)).total_seconds() <= 120:
        latest.last_seen_at = now
        return
    db.add(
        ChartSession(
            user_id=user.id,
            patient_id=patient.id,
            course_id=patient.course_id,
            started_at=now,
            last_seen_at=now,
        )
    )
    await log_event(
        db,
        action="chart.session",
        entity_type="patient",
        entity_id=str(patient.id),
        actor_user_id=user.id,
        course_id=patient.course_id,
        ip_address=ip,
    )


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _find(rows, item_id: uuid.UUID, label: str):
    for row in rows:
        if row.id == item_id:
            return row
    raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label} not found on this chart.")


async def _touch(db: AsyncSession, patient: Patient, actor: User, ip: str | None, action: str, detail: str) -> None:
    patient.updated_at = utcnow()
    await log_event(
        db,
        action=action,
        entity_type="patient",
        entity_id=str(patient.id),
        actor_user_id=actor.id,
        course_id=patient.course_id,
        ip_address=ip,
        detail=detail or None,
    )
