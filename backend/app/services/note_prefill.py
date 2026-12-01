"""Prefill a new note only with the sections the instructor turned on.

Name, date of birth, and MRN always show in the note header. They are not copied
into the body.
"""

from __future__ import annotations

from typing import Any

from app.clinical_sections import prefill_or_default
from app.models.clinical import Patient


def _vitals_block(patient: Patient) -> str:
    vitals = patient.vitals or []
    if not vitals:
        return ""
    visible = [v for v in vitals if (v.status or "recorded") != "entered_in_error"]
    if not visible:
        return ""
    return "; ".join(f"{v.label}: {v.value}" for v in visible)


def _labs_block(patient: Patient) -> str:
    labs = patient.labs or []
    if not labs:
        return ""
    parts: list[str] = []
    for lab in labs:
        flag = getattr(lab, "flag", None)
        parts.append(f"{lab.name} {lab.value} {lab.unit}" + (f" ({flag})" if flag else ""))
    return "; ".join(parts)


def _history_block(patient: Patient) -> str:
    allergies = patient.recorded_allergies
    if allergies:
        allergy = "; ".join(
            f"{a.substance} ({a.category})" + (f" {a.reaction}" if a.reaction else "") for a in allergies
        )
    else:
        allergy = "NKDA"
    meds = patient.medications or []
    med_text = "; ".join(f"{m.name} {m.dose} {m.route} {m.frequency}" for m in meds if m.status != "entered_in_error") or "None listed"
    problems = patient.problems or []
    pmh = "; ".join(p.description for p in problems if p.description) or "None listed"
    return "\n".join(
        [
            f"PMH: {pmh}",
            f"PSH: {patient.surgical_history or ''}",
            f"Medications: {med_text}",
            f"Allergies: {allergy}",
            f"FH: {patient.family_history or ''}",
            f"SH: {patient.social_history or ''}",
        ]
    )


def _side(value: str | None) -> str:
    return {"left": "L ", "right": "R ", "bilateral": "B "}.get(value or "", "")


def therapy_blocks(patient: Patient) -> dict[str, str]:
    """PT flowsheet as note text: this visit's measures and treatment, goal status, and the plan of care."""
    visit = patient.encounter
    rows = [row for row in (patient.therapy_records or []) if (row.status or "recorded") == "recorded"]
    this_visit = [row for row in rows if visit is not None and row.encounter_id == visit.id]
    measures = [row for row in this_visit if row.kind == "measure"]
    measure_text = "; ".join(
        f"{_side(row.side)}{row.label}: {row.value}{(' ' + row.unit) if row.unit else ''}" for row in measures
    )
    treatments = [row for row in this_visit if row.kind == "treatment"]
    minutes = sum(int((row.details or {}).get("minutes") or 0) for row in treatments)
    treatment_text = "; ".join(
        f"{row.label} ({(row.details or {}).get('minutes') or 0} min)" for row in treatments
    )
    if treatment_text:
        treatment_text += f". Total treatment time {minutes} min."
    goals = [row for row in rows if row.kind == "goal"]
    goal_text = "\n".join(
        f"{'LTG' if (row.details or {}).get('term') == 'long' else 'STG'}: {row.label} - "
        f"{str((row.details or {}).get('progress') or 'not_started').replace('_', ' ')}"
        for row in goals
    )
    plan = next((row for row in reversed(rows) if row.kind == "plan"), None)
    plan_text = ""
    if plan is not None:
        d = plan.details or {}
        parts = [
            d.get("frequency") and f"Frequency {d['frequency']}",
            d.get("duration_weeks") and f"for {d['duration_weeks']} weeks",
            d.get("prognosis") and f"prognosis {d['prognosis'].lower()}",
        ]
        plan_text = ", ".join(part for part in parts if part)
        if d.get("interventions"):
            plan_text = f"{plan_text}. Planned: {d['interventions']}" if plan_text else f"Planned: {d['interventions']}"
    return {"measures": measure_text, "interventions": treatment_text, "goals": goal_text, "plan": plan_text}


_TEMPLATE_FIELDS: dict[str, set[str]] = {
    "pharmacy_soap": {"subjective", "objective", "assessment", "plan"},
    "sbar": {"situation", "background", "assessment", "recommendation"},
    "phone_note": {"account"},
    "telehealth_visit": {"subjective", "objective", "assessment", "plan"},
    "pharmacy_mtm": {
        "reason", "med_experience", "objective", "medrec", "dx", "dtp", "rationale",
        "recommendations", "monitoring", "education", "followup",
    },
    "pt_daily_soap": {
        "visit_number", "subjective", "measures", "interventions", "dx", "progress",
        "plan", "goals",
    },
    "ot_daily_soap": {
        "visit_number", "subjective", "measures", "interventions", "dx", "progress", "plan", "goals",
    },
    "slp_treatment_note": {
        "subjective", "measures", "interventions", "dx", "progress", "recommendations", "plan", "goals",
    },
    "general_soap": {
        "cc", "hpi", "history", "ros", "exam", "dx", "rationale", "plan", "disposition",
    },
}


def diagnoses_from_patient(patient: Patient) -> list[dict[str, str]]:
    if "diagnoses" not in prefill_or_default(patient.prefill_sections):
        return []
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for problem in patient.problems or []:
        code = (problem.code or "").strip()
        if not code or code in seen:
            continue
        seen.add(code)
        out.append({"code": code, "label": problem.description or code})
    return out


def prefill_from_patient(template_id: str, patient: Patient) -> dict[str, Any]:
    enabled = set(prefill_or_default(patient.prefill_sections))
    if not enabled:
        return {}
    fields = _TEMPLATE_FIELDS.get(template_id, set())
    vitals = _vitals_block(patient) if "vitals" in enabled else ""
    labs = _labs_block(patient) if "labs" in enabled else ""
    objective = ". ".join(part for part in (vitals, labs) if part)
    meds = ""
    if "medications" in enabled:
        meds = "; ".join(
            f"{m.name} {m.dose} {m.route} {m.frequency}"
            for m in (patient.medications or [])
            if m.status == "active"
        )
    draft: dict[str, str] = {}

    def put(field_id: str, value: str) -> None:
        if field_id in fields and value.strip():
            draft[field_id] = value.strip()

    if "chief_complaint" in enabled:
        put("reason", patient.chief_complaint or "")
        put("cc", patient.chief_complaint or "")
        put("subjective", patient.chief_complaint or "")
        put("situation", patient.chief_complaint or "")
        put("account", patient.chief_complaint or "")
    if "hpi" in enabled:
        put("hpi", patient.hpi or "")
        put("background", patient.hpi or "")
    if objective:
        put("objective", objective)
        put("exam", objective)
        put("measures", objective or vitals)
    if "history" in enabled:
        put("history", _history_block(patient))
    if meds:
        put("med_experience", meds)
    if "therapy" in enabled:
        blocks = therapy_blocks(patient)
        if blocks["measures"]:
            draft.pop("measures", None)
            put("measures", ". ".join(part for part in (blocks["measures"], vitals) if part))
        put("interventions", blocks["interventions"])
        put("goals", blocks["goals"])
        put("plan", blocks["plan"])
    return draft
