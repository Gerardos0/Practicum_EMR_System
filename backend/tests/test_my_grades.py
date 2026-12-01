"""Students see their own grades and feedback; scores appear only after co-signature."""

import pytest

from tests.test_case_phase2 import _assign, _create, _docx
from tests.test_workflows import course_id, login


@pytest.mark.asyncio
async def test_my_grades_releases_scores_only_after_cosign(client):
    instructor, instructor_session = await login(client, "gerardo.sillas@utep.edu")
    student, me = await login(client, "daniel.reyes@miners.utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    master = await _create(client, instructor, course, lastName="GradedCase")
    uploaded = await client.post(
        f"/api/v1/cases/{master['id']}/rubric",
        headers=instructor,
        params={"role": "instructor"},
        files={"file": ("rubric.docx", _docx("Assessment (5 points)"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert uploaded.status_code == 200, uploaded.text
    chart = await _assign(client, instructor, course, master["id"], me["user"]["id"])

    created = await client.post(
        f"/api/v1/patients/{chart['id']}/notes",
        headers=student,
        params={"role": "student"},
        json={"templateId": "pharmacy_soap", "discipline": "pharmacy"},
    )
    note_id = created.json()["id"]
    routed = await client.patch(
        f"/api/v1/notes/{note_id}",
        headers=student,
        params={"role": "student"},
        json={"expectedVersion": created.json()["version"], "routedToId": instructor_session["user"]["id"]},
    )
    signed = await client.post(
        f"/api/v1/notes/{note_id}/sign",
        headers=student,
        params={"role": "student"},
        json={"expectedVersion": routed.json()["version"]},
    )
    assert signed.status_code == 200, signed.text
    guide = await client.get(
        f"/api/v1/patients/{chart['id']}/grading-guide", headers=instructor, params={"role": "instructor"},
    )
    criterion = guide.json()["criteria"][0]
    scored = await client.put(
        f"/api/v1/notes/{note_id}/scores",
        headers=instructor,
        params={"role": "instructor"},
        json={"criteria": [{"id": criterion["id"], "score": 4, "feedback": "Solid assessment", "maxPoints": 5}], "overallFeedback": "Nice work"},
    )
    assert scored.status_code == 200, scored.text

    def mine(payload):
        return next(item for item in payload if item["note"]["id"] == note_id)

    before = await client.get("/api/v1/my-grades", headers=student, params={"course_id": course, "role": "student"})
    assert before.status_code == 200, before.text
    pending = mine(before.json())
    assert pending["released"] is False
    assert pending.get("criteria", []) == []
    assert "Solid assessment" not in str(pending) and "Nice work" not in str(pending)

    cosigned = await client.post(
        f"/api/v1/notes/{note_id}/cosign", headers=instructor, params={"role": "instructor"}, json={"comment": "Good job"},
    )
    assert cosigned.status_code == 200, cosigned.text

    after = await client.get("/api/v1/my-grades", headers=student, params={"course_id": course, "role": "student"})
    graded = mine(after.json())
    assert graded["released"] is True
    assert graded["total"] == 4 and graded["maxTotal"] == 5
    assert graded["criteria"][0]["label"] == criterion["label"]
    assert graded["criteria"][0]["feedback"] == "Solid assessment"
    assert graded["overallFeedback"] == "Nice work"
    assert "Good job" in str(graded["note"]["feedback"])

    other, _ = await login(client, "ana.rios@miners.utep.edu")
    theirs = await client.get("/api/v1/my-grades", headers=other, params={"course_id": course, "role": "student"})
    assert all((item.get("note") or {}).get("id") != note_id for item in theirs.json())



@pytest.mark.asyncio
async def test_my_grades_requires_course_membership(client):
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    student, _ = await login(client, "daniel.reyes@miners.utep.edu")
    other_course = await course_id(client, instructor, "PHYT 6310")
    denied = await client.get("/api/v1/my-grades", headers=student, params={"course_id": other_course, "role": "student"})
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_my_grades_lists_assignments_before_they_are_started(client):
    """The gradebook shows every assigned chart, even with no note yet, and never practice charts."""
    instructor, _ = await login(client, "gerardo.sillas@utep.edu")
    student, me = await login(client, "daniel.reyes@miners.utep.edu")
    course = await course_id(client, instructor, "PHAR 5320")
    master = await _create(client, instructor, course, lastName="UnstartedCase")
    uploaded = await client.post(
        f"/api/v1/cases/{master['id']}/rubric",
        headers=instructor,
        params={"role": "instructor"},
        files={"file": ("rubric.docx", _docx("Assessment (5 points)"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert uploaded.status_code == 200, uploaded.text
    chart = await _assign(client, instructor, course, master["id"], me["user"]["id"])

    response = await client.get("/api/v1/my-grades", headers=student, params={"course_id": course, "role": "student"})
    assert response.status_code == 200, response.text
    rows = response.json()
    row = next(item for item in rows if item["patientId"] == chart["id"])
    assert row["status"] == "not_started"
    assert row.get("note") is None
    assert row["released"] is False
    assert row["mode"] == "assessment"
    assert row["pointsPossible"] == 5
    assert "total" not in row

    patients = await client.get("/api/v1/patients", headers=student, params={"course_id": course, "role": "student"})
    practice_ids = {item["patient"]["id"] for item in patients.json() if item["patient"]["mode"] == "practice"}
    assert practice_ids, "the demo course has practice charts"
    assert not practice_ids & {item["patientId"] for item in rows}
