"""Regression tests for the Nov 30, 2026 project audit (B-03, B-04, B-05, B-07, B-08)."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.user import User
from tests.test_workflows import course_id, login, patient_by_mrn


async def _fresh_assessment(client, instructor, course: str, student_email: str) -> tuple[dict, dict]:
    """Assign the course's case master to a student and return (chart, student session)."""
    student, me = await login(client, student_email)
    masters = await client.get("/api/v1/cases", headers=instructor, params={"course_id": course, "role": "instructor"})
    master = masters.json()[0]
    existing = await client.get("/api/v1/patients", headers=instructor, params={"course_id": course, "role": "instructor"})
    for row in existing.json():
        chart = row["patient"]
        if chart.get("ownerId") == me["user"]["id"] and chart["lastName"] == master["lastName"]:
            removed = await client.delete(
                f"/api/v1/patients/{chart['id']}", headers=instructor, params={"role": "instructor"}
            )
            assert removed.status_code == 204, removed.text
    assigned = await client.post(
        "/api/v1/patients",
        headers=instructor,
        params={"course_id": course, "role": "instructor"},
        json={"sourcePatientId": master["id"], "ownerId": me["user"]["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    return assigned.json(), {"headers": student, "session": me}



FLOW = ["Scheduled", "Checked in", "Roomed", "In progress", "Checked out"]


async def _walk_visit_to(client, headers, patient_id: str, target: str) -> None:
    """Move a chart's visit one step at a time from wherever it is to target (seeds start charts at different steps)."""
    chart = (await client.get(f"/api/v1/patients/{patient_id}", headers=headers, params={"role": "student"})).json()
    current = chart["status"]["encounter"]
    for step in FLOW[FLOW.index(current) + 1 : FLOW.index(target) + 1]:
        moved = await client.patch(
            f"/api/v1/patients/{patient_id}/status", headers=headers, params={"role": "student"}, json={"encounter": step}
        )
        assert moved.status_code == 200, moved.text

@pytest.mark.asyncio
async def test_practice_reset_clears_orders_referrals_extra_visits_and_placement(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    student, _ = await login(client, "sam.torres@miners.utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    rosa = await patient_by_mrn(client, instructor, course, "instructor", "TR-20001")
    start_visits = len(rosa["visits"])
    start_status = rosa["status"]["encounter"]

    await _walk_visit_to(client, student, rosa["id"], "Checked out")
    second = await client.post(f"/api/v1/patients/{rosa['id']}/encounters", headers=student, params={"role": "student"})
    assert second.status_code == 200, second.text
    added = await client.post(
        f"/api/v1/patients/{rosa['id']}/allergies",
        headers=student,
        params={"role": "student"},
        json={"substance": "Peanuts", "category": "food"},
    )
    assert added.status_code == 200, added.text
    order = await client.post(
        f"/api/v1/patients/{rosa['id']}/orders",
        headers=student,
        params={"role": "student"},
        json={"kind": "lab", "name": "BMP", "priority": "routine"},
    )
    assert order.status_code == 200, order.text
    referral = await client.post(
        f"/api/v1/patients/{rosa['id']}/referrals",
        headers=student,
        params={"role": "student"},
        json={"toDiscipline": "physical_therapy", "reason": "gait", "urgency": "routine"},
    )
    assert referral.status_code == 200, referral.text
    placed = await client.patch(
        f"/api/v1/patients/{rosa['id']}/placement",
        headers=instructor,
        params={"role": "instructor"},
        json={"unit": "4B", "room": "12", "bed": "A"},
    )
    assert placed.status_code == 200, placed.text

    reset = await client.post(f"/api/v1/patients/{rosa['id']}/reset", headers=instructor, params={"role": "instructor"})
    assert reset.status_code == 204, reset.text

    after = (await client.get(f"/api/v1/patients/{rosa['id']}", headers=instructor, params={"role": "instructor"})).json()
    assert after["status"]["encounter"] == start_status
    assert len(after["visits"]) == start_visits
    assert not any(item["substance"] == "Peanuts" for item in after["allergies"])
    assert any(med["name"] == "Lisinopril" for med in after["medications"])
    orders = await client.get(f"/api/v1/patients/{rosa['id']}/orders", headers=instructor, params={"role": "instructor"})
    assert orders.json() == []
    referrals = await client.get(f"/api/v1/patients/{rosa['id']}/referrals", headers=instructor, params={"role": "instructor"})
    assert referrals.json() == []
    assert not after.get("room")


@pytest.mark.asyncio
async def test_note_routes_only_to_a_course_instructor_and_queue_is_per_instructor(client):
    gerardo, gerardo_session = await login(client, "gerardo.sillas@utep.edu")
    joe, joe_session = await login(client, "joe.mota@utep.edu")
    course = await course_id(client, gerardo, "PHAR 5320")
    chart, student = await _fresh_assessment(client, gerardo, course, "sam.torres@miners.utep.edu")
    headers = student["headers"]

    created = await client.post(
        f"/api/v1/patients/{chart['id']}/notes",
        headers=headers,
        params={"role": "student"},
        json={"templateId": "pharmacy_mtm", "discipline": "pharmacy"},
    )
    assert created.status_code == 200, created.text
    note = created.json()

    classmate, classmate_session = await login(client, "ana.rios@miners.utep.edu")
    to_student = await client.patch(
        f"/api/v1/notes/{note['id']}",
        headers=headers,
        params={"role": "student"},
        json={"expectedVersion": note["version"], "routedToId": classmate_session["user"]["id"]},
    )
    assert to_student.status_code == 400
    to_nobody = await client.patch(
        f"/api/v1/notes/{note['id']}",
        headers=headers,
        params={"role": "student"},
        json={"expectedVersion": note["version"], "routedToId": str(uuid.uuid4())},
    )
    assert to_nobody.status_code == 400

    routed = await client.patch(
        f"/api/v1/notes/{note['id']}",
        headers=headers,
        params={"role": "student"},
        json={"expectedVersion": note["version"], "routedToId": joe_session["user"]["id"]},
    )
    assert routed.status_code == 200, routed.text
    signed = await client.post(
        f"/api/v1/notes/{note['id']}/sign",
        headers=headers,
        params={"role": "student"},
        json={"expectedVersion": routed.json()["version"]},
    )
    assert signed.status_code == 200, signed.text

    def ids(response):
        assert response.status_code == 200, response.text
        return {item["note"]["id"] for item in response.json()}

    joe_queue = ids(await client.get("/api/v1/review-queue", headers=joe, params={"course_id": course, "role": "instructor"}))
    gerardo_mine = ids(await client.get("/api/v1/review-queue", headers=gerardo, params={"course_id": course, "role": "instructor"}))
    gerardo_all = ids(
        await client.get(
            "/api/v1/review-queue", headers=gerardo, params={"course_id": course, "role": "instructor", "scope": "all"}
        )
    )
    assert note["id"] in joe_queue
    assert note["id"] not in gerardo_mine
    assert note["id"] in gerardo_all


@pytest.mark.asyncio
async def test_student_note_discipline_comes_from_the_course_seat(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    chart, student = await _fresh_assessment(client, instructor, course, "sam.torres@miners.utep.edu")
    created = await client.post(
        f"/api/v1/patients/{chart['id']}/notes",
        headers=student["headers"],
        params={"role": "student"},
        json={"templateId": "pt_daily_soap", "discipline": "physical_therapy"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["authorDiscipline"] == "pharmacy"


@pytest.mark.asyncio
async def test_ended_course_keeps_read_only_order_views(client):
    admin, _ = await login(client, "gerardo.sillas@utep.edu", role="admin")
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    rosa = await patient_by_mrn(client, instructor, course, "instructor", "TR-20001")
    ended = await client.post(f"/api/v1/courses/{course}/status", headers=admin, json={"status": "ended"})
    assert ended.status_code == 200, ended.text
    try:
        for path in ("orders", "medication-orders", "administrations"):
            response = await client.get(
                f"/api/v1/patients/{rosa['id']}/{path}", headers=instructor, params={"role": "instructor"}
            )
            assert response.status_code == 200, (path, response.text)
        blocked = await client.post(
            f"/api/v1/patients/{rosa['id']}/orders",
            headers=instructor,
            params={"role": "instructor"},
            json={"kind": "lab", "name": "BMP", "priority": "routine"},
        )
        assert blocked.status_code == 409
    finally:
        await client.post(f"/api/v1/courses/{course}/status", headers=admin, json={"status": "active"})


@pytest.mark.asyncio
async def test_read_only_requests_count_as_activity(client, db_session):
    headers, session = await login(client, "sam.torres@miners.utep.edu")
    user = await db_session.get(User, uuid.UUID(session["user"]["id"]))
    stale = datetime.now(timezone.utc) - timedelta(minutes=20)
    user.last_activity_at = stale
    await db_session.flush()

    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200

    stored = await db_session.scalar(select(User.last_activity_at).where(User.id == user.id))
    assert stored > stale + timedelta(minutes=15)
    refreshed = await client.post("/api/v1/auth/refresh", json={"refreshToken": session["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text


async def _submitted_note(client, instructor, instructor_session, course, student_email):
    chart, student = await _fresh_assessment(client, instructor, course, student_email)
    headers = student["headers"]
    created = await client.post(
        f"/api/v1/patients/{chart['id']}/notes",
        headers=headers,
        params={"role": "student"},
        json={"templateId": "pharmacy_mtm", "discipline": "pharmacy"},
    )
    assert created.status_code == 200, created.text
    routed = await client.patch(
        f"/api/v1/notes/{created.json()['id']}",
        headers=headers,
        params={"role": "student"},
        json={
            "expectedVersion": created.json()["version"],
            "routedToId": instructor_session["user"]["id"],
            "content": {"reason": "Blood sugar follow-up"},
        },
    )
    assert routed.status_code == 200, routed.text
    signed = await client.post(
        f"/api/v1/notes/{created.json()['id']}/sign",
        headers=headers,
        params={"role": "student"},
        json={"expectedVersion": routed.json()["version"]},
    )
    assert signed.status_code == 200, signed.text
    return signed.json(), headers


@pytest.mark.asyncio
async def test_returned_note_reopens_for_the_student_to_edit_and_resubmit(client):
    instructor, instructor_session = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    note, student = await _submitted_note(client, instructor, instructor_session, course, "sam.torres@miners.utep.edu")

    returned = await client.post(
        f"/api/v1/notes/{note['id']}/return", headers=instructor, params={"role": "instructor"},
        json={"comment": "Prioritize the UTI before the diabetes."},
    )
    assert returned.status_code == 200, returned.text
    assert returned.json()["status"] == "returned"
    assert returned.json()["bodyLocked"] is False

    addendum = await client.post(
        f"/api/v1/notes/{note['id']}/addenda", headers=student, params={"role": "student"}, json={"body": "fix"}
    )
    assert addendum.status_code == 409

    edited = await client.patch(
        f"/api/v1/notes/{note['id']}",
        headers=student,
        params={"role": "student"},
        json={"expectedVersion": returned.json()["version"], "content": {"reason": "UTI first, then diabetes"}},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["content"]["reason"] == "UTI first, then diabetes"
    resubmitted = await client.post(
        f"/api/v1/notes/{note['id']}/sign",
        headers=student,
        params={"role": "student"},
        json={"expectedVersion": edited.json()["version"]},
    )
    assert resubmitted.status_code == 200, resubmitted.text
    assert resubmitted.json()["status"] == "pending_review"
    assert resubmitted.json()["bodyLocked"] is True


@pytest.mark.asyncio
async def test_instructor_correction_is_an_attributed_addendum(client):
    instructor, instructor_session = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    note, student = await _submitted_note(client, instructor, instructor_session, course, "sam.torres@miners.utep.edu")

    denied = await client.post(
        f"/api/v1/notes/{note['id']}/corrections", headers=student, params={"role": "student"}, json={"body": "x"}
    )
    assert denied.status_code == 403
    corrected = await client.post(
        f"/api/v1/notes/{note['id']}/corrections",
        headers=instructor,
        params={"role": "instructor"},
        json={"body": "Metformin ER should be 2000 mg with the evening meal."},
    )
    assert corrected.status_code == 200, corrected.text
    body = corrected.json()
    assert body["status"] == "pending_review"
    assert body["content"]["reason"] == "Blood sugar follow-up"  # the student's text is unchanged
    assert body["addenda"][-1]["byInstructor"] is True
    assert body["addenda"][-1]["body"].startswith("Metformin ER")


def _rubric_table_docx() -> bytes:
    import io

    import docx

    document = docx.Document()
    document.add_paragraph("SOAP note rubric")
    rows = [("Criterion", "Description", "Points"), ("Chief complaint", "In the patient's words", "2"),
            ("Assessment", "Problems in priority order", "10"), ("Total", "", "12")]
    table = document.add_table(rows=len(rows), cols=3)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_table_rubric_imports_and_instructor_can_edit_criteria(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    uploaded = await client.post(
        f"/api/v1/courses/{course}/grading-guide",
        headers=instructor,
        files={"file": ("rubric.docx", _rubric_table_docx(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert uploaded.status_code == 200, uploaded.text
    criteria = uploaded.json()["gradingGuide"]["criteria"]
    assert [(item["label"], item["max_points"]) for item in criteria] == [("Chief complaint", 2), ("Assessment", 10)]

    edited = criteria + [{"label": "Plan", "detail": "Evidence-based", "max_points": 8}]
    saved = await client.put(f"/api/v1/courses/{course}/grading-guide", headers=instructor, json={"criteria": edited})
    assert saved.status_code == 200, saved.text
    assert [item["label"] for item in saved.json()["gradingGuide"]["criteria"]] == ["Chief complaint", "Assessment", "Plan"]
    assert saved.json()["gradingGuide"]["file_name"] == "rubric.docx"

    bad = await client.put(f"/api/v1/courses/{course}/grading-guide", headers=instructor, json={"criteria": []})
    assert bad.status_code == 422
    student, _ = await login(client, "sam.torres@miners.utep.edu")
    denied = await client.put(f"/api/v1/courses/{course}/grading-guide", headers=student, json={"criteria": edited})
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_appointments_booked_by_instructor_on_case_and_student_on_own_chart(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    masters = await client.get("/api/v1/cases", headers=instructor, params={"course_id": course, "role": "instructor"})
    master = masters.json()[0]
    on_case = await client.post(
        f"/api/v1/patients/{master['id']}/appointments",
        headers=instructor,
        params={"role": "instructor"},
        json={"when": "2026-12-14T15:00:00Z", "kind": "Diabetes clinic follow-up", "withWhom": "PharmD clinic"},
    )
    assert on_case.status_code == 200, on_case.text

    chart, student = await _fresh_assessment(client, instructor, course, "sam.torres@miners.utep.edu")
    listed = await client.get(f"/api/v1/patients/{chart['id']}/appointments", headers=student["headers"], params={"role": "student"})
    assert any(item["kind"] == "Diabetes clinic follow-up" for item in listed.json())

    booked = await client.post(
        f"/api/v1/patients/{chart['id']}/appointments",
        headers=student["headers"],
        params={"role": "student"},
        json={"when": "2027-01-11T16:30:00", "kind": "Recheck A1c", "withWhom": "Dr. Patel"},
    )
    assert booked.status_code == 200, booked.text
    assert booked.json()["status"] == "scheduled"
    cancelled = await client.patch(
        f"/api/v1/appointments/{booked.json()['id']}",
        headers=student["headers"],
        params={"role": "student"},
        json={"status": "cancelled"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    classmate, _ = await login(client, "ana.rios@miners.utep.edu")
    blocked = await client.post(
        f"/api/v1/patients/{chart['id']}/appointments",
        headers=classmate,
        params={"role": "student"},
        json={"when": "2027-01-11T16:30:00", "kind": "x", "withWhom": "y"},
    )
    assert blocked.status_code == 403
    on_master = await client.post(
        f"/api/v1/patients/{master['id']}/appointments",
        headers=student["headers"],
        params={"role": "student"},
        json={"when": "2027-01-11T16:30:00", "kind": "x", "withWhom": "y"},
    )
    assert on_master.status_code == 403


@pytest.mark.asyncio
async def test_referral_reaches_the_receiving_discipline_queue(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    writer, _ = await login(client, "sam.torres@miners.utep.edu")
    receiver, _ = await login(client, "ana.rios@miners.utep.edu")
    rosa = await patient_by_mrn(client, instructor, course, "instructor", "TR-20001")

    created = await client.post(
        f"/api/v1/patients/{rosa['id']}/referrals",
        headers=writer,
        params={"role": "student"},
        json={"toDiscipline": "pharmacy", "reason": "Medication review for polypharmacy", "urgency": "routine"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "sent"
    referral_id = created.json()["id"]

    queue = await client.get("/api/v1/referrals", headers=receiver, params={"course_id": course, "role": "student"})
    assert queue.status_code == 200, queue.text
    assert referral_id in {item["id"] for item in queue.json()}
    staff_queue = await client.get("/api/v1/referrals", headers=instructor, params={"course_id": course, "role": "instructor"})
    assert referral_id in {item["id"] for item in staff_queue.json()}

    own = await client.patch(
        f"/api/v1/referrals/{referral_id}", headers=writer, params={"role": "student"}, json={"status": "accepted"}
    )
    assert own.status_code == 403
    accepted = await client.patch(
        f"/api/v1/referrals/{referral_id}",
        headers=receiver,
        params={"role": "student"},
        json={"status": "accepted", "note": "Will see Thursday."},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["respondedByName"]


def test_allergy_and_duplicate_checks_flag_known_classes():
    from types import SimpleNamespace

    from app.services.med_safety import allergy_flags, duplicate_flags

    penicillin = SimpleNamespace(substance="Penicillin", reaction="hives", category="medication")
    peanuts = SimpleNamespace(substance="Peanuts", reaction="anaphylaxis", category="food")
    assert [f["code"] for f in allergy_flags(["Amoxicillin 500 mg"], [penicillin, peanuts])] == ["allergy_match"]
    assert allergy_flags(["Metformin"], [penicillin, peanuts]) == []
    sulfa = SimpleNamespace(substance="Sulfa drugs", reaction="rash", category="medication")
    assert allergy_flags(["sulfamethoxazole-trimethoprim"], [sulfa])

    lisinopril = SimpleNamespace(name="Lisinopril", generic_name=None, brand_names=[], status="active")
    stopped = SimpleNamespace(name="Atorvastatin", generic_name=None, brand_names=[], status="discontinued")
    assert [f["code"] for f in duplicate_flags(["Enalapril"], [lisinopril, stopped])] == ["duplicate_therapy"]
    assert duplicate_flags(["Lisinopril"], [lisinopril])
    assert duplicate_flags(["Simvastatin"], [lisinopril, stopped]) == []


@pytest.mark.asyncio
async def test_adding_a_medication_the_patient_is_allergic_to_raises_an_alert(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    rosa = await patient_by_mrn(client, instructor, course, "instructor", "TR-20001")
    allergy = await client.post(
        f"/api/v1/patients/{rosa['id']}/allergies",
        headers=instructor,
        params={"role": "instructor"},
        json={"substance": "Penicillin", "reaction": "hives", "category": "medication"},
    )
    assert allergy.status_code == 200, allergy.text
    added = await client.post(
        f"/api/v1/patients/{rosa['id']}/medications",
        headers=instructor,
        params={"role": "instructor"},
        json={"name": "Amoxicillin", "dose": "500 mg", "route": "PO", "frequency": "TID"},
    )
    assert added.status_code == 200, added.text
    amoxicillin = next(med for med in added.json()["medications"] if med["name"] == "Amoxicillin")
    assert "allergy_match" in {flag["code"] for flag in amoxicillin["flags"]}


@pytest.mark.asyncio
async def test_immunizations_are_charted_copied_from_the_case_and_reset(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    created = await client.post(
        "/api/v1/cases",
        headers=instructor,
        params={"course_id": course, "role": "instructor"},
        json={
            "firstName": "Imm", "lastName": "Case", "dob": "1960-02-01", "sexAtBirth": "Female",
            "chiefComplaint": "Annual visit", "hpi": "Due for vaccines.",
            "immunizations": [{"vaccine": "Tdap", "administeredOn": "2019-05-01", "dose": "0.5 mL IM"}],
        },
    )
    assert created.status_code == 200, created.text
    assert [row["vaccine"] for row in created.json()["immunizations"]] == ["Tdap"]

    student, me = await login(client, "sam.torres@miners.utep.edu")
    assigned = await client.post(
        "/api/v1/patients",
        headers=instructor,
        params={"course_id": course, "role": "instructor"},
        json={"sourcePatientId": created.json()["id"], "ownerId": me["user"]["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    chart_id = assigned.json()["id"]
    assert [row["vaccine"] for row in assigned.json()["immunizations"]] == ["Tdap"]

    added = await client.post(
        f"/api/v1/patients/{chart_id}/immunizations",
        headers=student,
        params={"role": "student"},
        json={"vaccine": "Influenza, inactivated", "administeredOn": "2026-10-15"},
    )
    assert added.status_code == 200, added.text
    flu = next(row for row in added.json()["immunizations"] if row["vaccine"].startswith("Influenza"))
    future = await client.post(
        f"/api/v1/patients/{chart_id}/immunizations",
        headers=student,
        params={"role": "student"},
        json={"vaccine": "Shingles", "administeredOn": "2099-01-01"},
    )
    assert future.status_code == 422
    removed = await client.post(
        f"/api/v1/patients/{chart_id}/immunizations/{flu['id']}/entered-in-error",
        headers=student,
        params={"role": "student"},
    )
    assert removed.status_code == 200, removed.text
    assert [row["vaccine"] for row in removed.json()["immunizations"]] == ["Tdap"]


@pytest.mark.asyncio
async def test_lab_order_is_resulted_into_the_labs_list(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    chart, student = await _fresh_assessment(client, instructor, course, "sam.torres@miners.utep.edu")
    headers = student["headers"]
    ordered = await client.post(
        f"/api/v1/patients/{chart['id']}/orders",
        headers=headers,
        params={"role": "student"},
        json={"kind": "lab", "name": "Basic metabolic panel", "priority": "routine", "specimen": "Blood"},
    )
    assert ordered.status_code == 200, ordered.text
    order_id = ordered.json()["id"]

    partial = await client.post(
        f"/api/v1/patients/{chart['id']}/orders/{order_id}/result",
        headers=instructor,
        params={"role": "instructor"},
        json={"name": "Potassium", "value": "5.8", "unit": "mEq/L", "referenceRange": "3.5-5.0", "flag": "H",
              "collectedAt": "2026-11-20", "final": False},
    )
    assert partial.status_code == 200, partial.text
    assert partial.json()["status"] == "ordered"
    final = await client.post(
        f"/api/v1/patients/{chart['id']}/orders/{order_id}/result",
        headers=instructor,
        params={"role": "instructor"},
        json={"name": "Creatinine", "value": "1.6", "unit": "mg/dL", "referenceRange": "0.6-1.2", "flag": "H",
              "collectedAt": "2026-11-20"},
    )
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "resulted"
    assert final.json()["resultedByName"]

    after = await client.get(f"/api/v1/patients/{chart['id']}", headers=headers, params={"role": "student"})
    linked = [lab for lab in after.json()["labs"] if lab.get("orderId") == order_id]
    assert {lab["name"] for lab in linked} == {"Potassium", "Creatinine"}

    again = await client.patch(
        f"/api/v1/patients/{chart['id']}/orders/{order_id}",
        headers=headers,
        params={"role": "student"},
        json={"status": "cancelled"},
    )
    assert again.status_code == 409


@pytest.mark.asyncio
async def test_admin_archives_a_sim_lab_room_and_check_in_skips_it(client):
    admin, _ = await login(client, "gerardo.sillas@utep.edu", role="admin")
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    rooms = await client.get("/api/v1/sim-lab/rooms", headers=admin)
    assert rooms.status_code == 200, rooms.text
    room = rooms.json()[0]

    denied = await client.post(f"/api/v1/sim-lab/rooms/{room['id']}/archive", headers=instructor)
    assert denied.status_code == 403
    archived = await client.post(f"/api/v1/sim-lab/rooms/{room['id']}/archive", headers=admin)
    assert archived.status_code == 200, archived.text
    assert archived.json()["archivedAt"]

    visible = await client.get(f"/api/v1/courses/{course}/sim-lab/rooms", headers=instructor, params={"role": "instructor"})
    assert room["id"] not in {item["id"] for item in visible.json()}
    _, ana = await login(client, "ana.rios@miners.utep.edu")
    blocked = await client.post(
        f"/api/v1/courses/{course}/sim-lab/assignments",
        headers=instructor,
        params={"role": "instructor"},
        json={"userId": ana["user"]["id"], "roomId": room["id"], "sessionDate": "2026-12-01"},
    )
    assert blocked.status_code == 409

    restored = await client.post(f"/api/v1/sim-lab/rooms/{room['id']}/restore", headers=admin)
    assert restored.status_code == 200
    assert restored.json().get("archivedAt") is None


@pytest.mark.asyncio
async def test_admin_can_read_a_course_at_risk_report(client):
    admin, _ = await login(client, "gerardo.sillas@utep.edu", role="admin")
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    report = await client.get(f"/api/v1/reports/courses/{course}/at-risk", headers=admin, params={"role": "admin"})
    assert report.status_code == 200, report.text
    assert "students" in report.json()


def test_login_throttle_counts_only_failures(monkeypatch):
    """A lab section signing in from one campus address must not trip the throttle; repeated failures do."""
    from fastapi import HTTPException as _HTTPException

    from app.api.routes import auth as auth_routes

    monkeypatch.setattr(auth_routes, "_throttle_enabled", lambda: True)
    auth_routes.clear_login_rate_limits()
    try:
        ip = "10.0.0.9"
        for _ in range(auth_routes._LOGIN_MAX * 2):  # many successful sign-ins never record a hit
            auth_routes._rate_limit_login(ip)
        for _ in range(auth_routes._LOGIN_MAX):
            auth_routes._record_login_failure(ip)
        with pytest.raises(_HTTPException) as err:
            auth_routes._rate_limit_login(ip)
        assert err.value.status_code == 429
        auth_routes._rate_limit_login("10.0.0.10")  # other addresses are unaffected
    finally:
        auth_routes.clear_login_rate_limits()


async def test_rooming_review_marks_the_current_visit_and_reset_clears_it(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    student, _ = await login(client, "sam.torres@miners.utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    rosa = await patient_by_mrn(client, instructor, course, "instructor", "TR-20001")
    url = f"/api/v1/patients/{rosa['id']}/visit/review"

    bad = await client.post(url, headers=student, params={"role": "student"}, json={"section": "problems"})
    assert bad.status_code == 422

    for section in ("allergies", "medications"):
        done = await client.post(url, headers=student, params={"role": "student"}, json={"section": section})
        assert done.status_code == 200, done.text
    visit = next(v for v in done.json()["visits"] if v["current"])
    assert visit["allergiesReviewedByName"] == "Sam Torres"
    assert visit["medsReviewedByName"] == "Sam Torres"
    assert visit["allergiesReviewedAt"] and visit["medsReviewedAt"]

    # A new visit starts unreviewed, and reviewing before check-in is refused.
    await _walk_visit_to(client, student, rosa["id"], "Checked out")
    after_checkout = await client.post(url, headers=student, params={"role": "student"}, json={"section": "allergies"})
    assert after_checkout.status_code == 409
    second = await client.post(f"/api/v1/patients/{rosa['id']}/encounters", headers=student, params={"role": "student"})
    fresh = next(v for v in second.json()["visits"] if v["current"])
    assert fresh.get("allergiesReviewedAt") is None
    early = await client.post(url, headers=student, params={"role": "student"}, json={"section": "allergies"})
    assert early.status_code == 409

    reset = await client.post(f"/api/v1/patients/{rosa['id']}/reset", headers=instructor, params={"role": "instructor"})
    assert reset.status_code == 204, reset.text
    restored = await patient_by_mrn(client, instructor, course, "instructor", "TR-20001")
    assert all(v.get("allergiesReviewedAt") is None and v.get("medsReviewedAt") is None for v in restored["visits"])


async def test_rooming_review_is_limited_to_the_assigned_student(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    rows = (await client.get("/api/v1/patients", headers=instructor, params={"course_id": course, "role": "instructor"})).json()
    owned = next(r["patient"] for r in rows if r["patient"].get("ownerId") and r["patient"]["mode"] == "assessment")
    owner_email = None
    for email in ("maria.gonzalez", "daniel.reyes", "sam.torres", "ana.rios"):
        _, me = await login(client, f"{email}@miners.utep.edu")
        if me["user"]["id"] == owned["ownerId"]:
            owner_email = email
    other = next(e for e in ("maria.gonzalez", "daniel.reyes", "sam.torres", "ana.rios") if e != owner_email)
    peer, _ = await login(client, f"{other}@miners.utep.edu")
    denied = await client.post(
        f"/api/v1/patients/{owned['id']}/visit/review", headers=peer, params={"role": "student"}, json={"section": "allergies"}
    )
    assert denied.status_code in (403, 404)


async def _pt_case(client, instructor, course):
    created = await client.post(
        "/api/v1/cases",
        headers=instructor,
        params={"course_id": course, "role": "instructor"},
        json={
            "firstName": "Flow", "lastName": "Sheet", "dob": "1990-04-02", "sexAtBirth": "Male",
            "chiefComplaint": "Knee pain after a fall", "hpi": "Right knee pain for two weeks.",
        },
    )
    assert created.status_code == 200, created.text
    return created.json()["id"]


@pytest.mark.asyncio
async def test_phyt_course_is_a_physical_therapy_course(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    courses = (await client.get("/api/v1/courses", headers=instructor)).json()
    tracks = {row["code"]: row.get("track") for row in courses}
    assert tracks["PHYT 6310"] == "physical_therapy"
    assert tracks["PHAR 5320"] == "pharmacy"
    _, luis = await login(client, "luis.ortega@miners.utep.edu")
    student_roles = [row for row in luis["user"]["roles"] if row["role"] == "student"]
    assert student_roles and all(row["discipline"] == "physical_therapy" for row in student_roles)


@pytest.mark.asyncio
async def test_therapy_flowsheet_measures_goals_plan_and_treatment(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHYT 6310")
    case_id = await _pt_case(client, instructor, course)
    url = f"/api/v1/patients/{case_id}/therapy"
    params = {"role": "instructor"}

    missing_value = await client.post(url, headers=instructor, params=params, json={"kind": "measure", "category": "rom", "label": "Knee flexion"})
    assert missing_value.status_code == 422
    bad_category = await client.post(url, headers=instructor, params=params, json={"kind": "measure", "category": "vibes", "label": "Knee", "value": "1"})
    assert bad_category.status_code == 422

    rom = await client.post(url, headers=instructor, params=params, json={
        "kind": "measure", "category": "rom", "label": "Knee flexion (AROM)", "side": "right", "value": "0-95", "unit": "deg",
    })
    assert rom.status_code == 200, rom.text
    goal = await client.post(url, headers=instructor, params=params, json={
        "kind": "goal", "label": "Climb one flight of stairs reciprocally without a rail",
        "details": {"term": "long", "baseline": "Step-to with rail", "target": "Reciprocal, no rail", "targetDate": "2026-12-20"},
    })
    assert goal.status_code == 200, goal.text
    plan1 = await client.post(url, headers=instructor, params=params, json={"kind": "plan", "details": {"frequency": "2x/week", "durationWeeks": 6, "prognosis": "Good"}})
    plan2 = await client.post(url, headers=instructor, params=params, json={"kind": "plan", "details": {"frequency": "3x/week", "durationWeeks": 4, "prognosis": "Good"}})
    assert plan1.status_code == plan2.status_code == 200
    treat = await client.post(url, headers=instructor, params=params, json={
        "kind": "treatment", "category": "therapeutic_exercise", "label": "Quad sets, SLR", "details": {"minutes": 23},
    })
    assert treat.status_code == 200, treat.text
    rows = treat.json()["therapyRecords"]
    plans = [r for r in rows if r["kind"] == "plan"]
    assert sorted(p["status"] for p in plans) == ["recorded", "superseded"]
    assert next(p for p in plans if p["status"] == "recorded")["details"]["frequency"] == "3x/week"
    the_goal = next(r for r in rows if r["kind"] == "goal")
    assert the_goal["details"]["term"] == "long" and the_goal["details"]["progress"] == "not_started"
    assert the_goal["details"]["targetDate"] == "2026-12-20" and the_goal["details"]["baseline"] == "Step-to with rail"
    current_plan = next(p for p in plans if p["status"] == "recorded")
    assert current_plan["details"]["durationWeeks"] == 4
    measure = next(r for r in rows if r["kind"] == "measure")
    assert measure["side"] == "right" and measure["value"] == "0-95"

    met = await client.patch(f"{url}/{the_goal['id']}", headers=instructor, params=params, json={"details": {"progress": "met"}})
    assert met.status_code == 200, met.text
    updated = next(r for r in met.json()["therapyRecords"] if r["id"] == the_goal["id"])
    assert updated["details"]["progress"] == "met" and updated["details"]["baseline"] == "Step-to with rail"
    not_a_goal = await client.patch(f"{url}/{measure['id']}", headers=instructor, params=params, json={"details": {"progress": "met"}})
    assert not_a_goal.status_code == 409
    eie = await client.post(f"{url}/{measure['id']}/entered-in-error", headers=instructor, params=params)
    assert eie.status_code == 200
    again = await client.post(f"{url}/{measure['id']}/entered-in-error", headers=instructor, params=params)
    assert again.status_code == 409


@pytest.mark.asyncio
async def test_therapy_baseline_copies_to_the_student_and_only_they_chart_on_it(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHYT 6310")
    case_id = await _pt_case(client, instructor, course)
    await client.post(f"/api/v1/patients/{case_id}/therapy", headers=instructor, params={"role": "instructor"}, json={
        "kind": "measure", "category": "outcome", "label": "LEFS", "value": "38", "unit": "/80",
    })
    student, me = await login(client, "luis.ortega@miners.utep.edu")
    assigned = await client.post(
        "/api/v1/patients", headers=instructor, params={"course_id": course, "role": "instructor"},
        json={"sourcePatientId": case_id, "ownerId": me["user"]["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    chart = assigned.json()
    assert [r["label"] for r in chart["therapyRecords"]] == ["LEFS"]

    mine = await client.post(f"/api/v1/patients/{chart['id']}/therapy", headers=student, params={"role": "student"}, json={
        "kind": "measure", "category": "mmt", "label": "Quadriceps", "side": "right", "value": "4-/5",
    })
    assert mine.status_code == 200, mine.text
    assert len(mine.json()["therapyRecords"]) == 2

    peer, _ = await login(client, "carlos.mendoza@miners.utep.edu")
    denied = await client.post(f"/api/v1/patients/{chart['id']}/therapy", headers=peer, params={"role": "student"}, json={
        "kind": "measure", "category": "mmt", "label": "Quadriceps", "value": "5/5",
    })
    assert denied.status_code in (403, 404)


@pytest.mark.asyncio
async def test_medication_history_records_what_the_patient_takes(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    created = await client.post(
        "/api/v1/cases", headers=instructor, params={"course_id": course, "role": "instructor"},
        json={
            "firstName": "Med", "lastName": "History", "dob": "1958-03-03", "sexAtBirth": "Female",
            "chiefComplaint": "Medication review", "hpi": "Brings her pill bottles.",
            "medications": [{"name": "Lisinopril", "dose": "10 mg", "route": "PO", "frequency": "Daily"}],
        },
    )
    assert created.status_code == 200, created.text
    student, me = await login(client, "sam.torres@miners.utep.edu")
    assigned = await client.post(
        "/api/v1/patients", headers=instructor, params={"course_id": course, "role": "instructor"},
        json={"sourcePatientId": created.json()["id"], "ownerId": me["user"]["id"]},
    )
    chart = assigned.json()
    med = chart["medications"][0]
    url = f"/api/v1/patients/{chart['id']}/medications/{med['id']}/reconcile"

    needs_note = await client.post(url, headers=student, params={"role": "student"}, json={"status": "taking_differently"})
    assert needs_note.status_code == 422
    unknown = await client.post(url, headers=student, params={"role": "student"}, json={"status": "sometimes"})
    assert unknown.status_code == 422
    ok = await client.post(url, headers=student, params={"role": "student"}, json={"status": "taking_differently", "note": "Takes it every other day to save pills"})
    assert ok.status_code == 200, ok.text
    row = next(m for m in ok.json()["medications"] if m["id"] == med["id"])
    assert row["reconcileStatus"] == "taking_differently"
    assert row["reconciledByName"] == "Sam Torres"
    assert row["dose"] == "10 mg"  # documenting the history doesn't change the medication itself


@pytest.mark.asyncio
async def test_assigned_copy_and_its_visit_start_in_progress(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    created = await client.post(
        "/api/v1/cases", headers=instructor, params={"course_id": course, "role": "instructor"},
        json={"firstName": "Mid", "lastName": "Visit", "dob": "1970-01-01", "sexAtBirth": "Female", "chiefComplaint": "Cough", "hpi": "Three days."},
    )
    master = created.json()
    moved = await client.patch(
        f"/api/v1/patients/{master['id']}/status", headers=instructor, params={"role": "instructor"}, json={"encounter": "Roomed"},
    )
    assert moved.status_code == 200, moved.text
    _, me = await login(client, "sam.torres@miners.utep.edu")
    copy = await client.post(
        "/api/v1/patients", headers=instructor, params={"course_id": course, "role": "instructor"},
        json={"sourcePatientId": master["id"], "ownerId": me["user"]["id"]},
    )
    assert copy.status_code == 200, copy.text
    body = copy.json()
    current = next(v for v in body["visits"] if v["current"])
    # Homework has no check-in or rooming: chart and visit both start In progress, whatever the case master says.
    assert body["status"]["encounter"] == "In progress"
    assert current["status"] == "In progress"


def test_password_policy_blocks_weak_choices():
    from app.core.password_policy import password_problem

    assert password_problem("aaaaaaaa") is not None
    assert password_problem("aaaaaaaaaaaa") is not None  # long but no variety
    assert password_problem("Password123") is not None
    assert password_problem("practicum-demo") is not None
    assert password_problem("12345678901") is not None
    assert password_problem("sam.torres2026!", email="sam.torres@miners.utep.edu") is not None
    assert password_problem("blue canyon sunrise") is None


@pytest.mark.asyncio
async def test_change_password_enforces_the_policy(client):
    headers, _ = await login(client, "sam.torres@miners.utep.edu")
    weak = await client.post(
        "/api/v1/auth/change-password", headers=headers, json={"currentPassword": "practicum-demo", "newPassword": "aaaaaaaa"},
    )
    assert weak.status_code == 422
    strong = await client.post(
        "/api/v1/auth/change-password", headers=headers, json={"currentPassword": "practicum-demo", "newPassword": "blue canyon sunrise"},
    )
    assert strong.status_code == 204, strong.text


@pytest.mark.asyncio
async def test_removed_allergy_is_kept_as_entered_in_error_and_stops_alerting(client, db_session):
    from app.models.clinical import Allergy

    gerardo, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, gerardo, "PHAR 5320")
    chart, student = await _fresh_assessment(client, gerardo, course, "sam.torres@miners.utep.edu")
    headers, params = student["headers"], {"role": "student"}
    added = await client.post(
        f"/api/v1/patients/{chart['id']}/allergies", headers=headers, params=params,
        json={"substance": "Penicillin", "reaction": "Hives", "category": "medication"},
    )
    assert added.status_code == 200, added.text
    allergy_id = next(a["id"] for a in added.json()["allergies"] if a["substance"] == "Penicillin")

    removed = await client.delete(f"/api/v1/patients/{chart['id']}/allergies/{allergy_id}", headers=headers, params=params)
    assert removed.status_code == 200, removed.text
    assert "Penicillin" not in [a["substance"] for a in removed.json()["allergies"]]
    row = await db_session.get(Allergy, uuid.UUID(allergy_id))
    assert row is not None and row.status == "entered_in_error"  # still in the chart's history

    again = await client.delete(f"/api/v1/patients/{chart['id']}/allergies/{allergy_id}", headers=headers, params=params)
    assert again.status_code == 409
    med = await client.post(
        f"/api/v1/patients/{chart['id']}/medications", headers=headers, params=params,
        json={"name": "Amoxicillin", "dose": "500 mg", "route": "PO", "frequency": "TID"},
    )
    assert med.status_code == 200, med.text  # no allergy alert from the removed entry


@pytest.mark.asyncio
async def test_audit_events_are_append_only(db_session):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    row_id = (await db_session.execute(text(
        "INSERT INTO audit_events (action, entity_type) VALUES ('test.append_only', 'test') RETURNING id"
    ))).scalar_one()
    for statement in (f"DELETE FROM audit_events WHERE id = {row_id}", f"UPDATE audit_events SET action = 'x' WHERE id = {row_id}"):
        savepoint = await db_session.begin_nested()
        with pytest.raises(DBAPIError, match="append-only"):
            await db_session.execute(text(statement))
        await savepoint.rollback()


@pytest.mark.asyncio
async def test_audit_log_pages_back_with_a_cursor(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    params = {"course_id": course, "role": "instructor"}
    first = await client.get("/api/v1/audit", headers=instructor, params={**params, "limit": 3})
    assert first.status_code == 200, first.text
    page1 = first.json()
    assert len(page1) == 3
    ids = [int(row["id"]) for row in page1]
    assert ids == sorted(ids, reverse=True)
    second = await client.get("/api/v1/audit", headers=instructor, params={**params, "limit": 3, "before": ids[-1]})
    page2 = [int(row["id"]) for row in second.json()]
    assert page2 and max(page2) < min(ids)
    too_big = await client.get("/api/v1/audit", headers=instructor, params={**params, "limit": 5000})
    assert too_big.status_code == 422


@pytest.mark.asyncio
async def test_permissions_have_one_source(client, db_session):
    from sqlalchemy.orm import selectinload

    from app.models.user import Role
    from app.services.access import ROLE_PERMISSIONS

    _, body = await login(client, "gerardo.sillas@utep.edu")
    for assignment in body["user"]["roles"]:
        assert assignment["permissions"] == sorted(ROLE_PERMISSIONS[assignment["role"]])
    roles = (await db_session.scalars(select(Role).options(selectinload(Role.permissions)))).all()
    for role in roles:
        assert sorted(p.code for p in role.permissions) == sorted(ROLE_PERMISSIONS.get(role.code, [])), role.code


@pytest.mark.asyncio
async def test_patient_list_query_count_does_not_grow_with_patients(client):
    """B-23: the list used to run several queries per chart."""
    from sqlalchemy import event

    from app.db.session import engine

    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    statements: list[str] = []

    def count(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", count)
    try:
        response = await client.get("/api/v1/patients", headers=instructor, params={"course_id": course, "role": "instructor"})
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", count)
    assert response.status_code == 200
    charts = len(response.json())
    assert charts > 10
    note_queries = [s for s in statements if "FROM clinical_notes" in s]
    assert len(note_queries) <= 2, len(note_queries)
