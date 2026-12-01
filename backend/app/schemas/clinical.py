import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import APIModel

DisciplineCode = Literal[
    "pharmacy", "physical_therapy", "occupational_therapy", "speech_language_pathology", "nursing"
]
NoteTemplate = Literal[
    "pharmacy_soap", "sbar", "phone_note", "telehealth_visit", "pharmacy_mtm", "pt_daily_soap",
    "ot_daily_soap", "slp_treatment_note", "general_soap"
]
RoleCode = Literal["student", "instructor", "course_coordinator", "admin", "front_desk", "patient"]
CourseStatus = Literal["planned", "active", "ended", "archived"]


class RoleAssignmentOut(APIModel):
    role: str
    discipline: str | None = None
    course_ids: list[str]
    # What this role may do, from services.access.ROLE_PERMISSIONS: the one source the UI also reads (B-19).
    permissions: list[str] = []


class PublicUser(APIModel):
    id: str
    full_name: str
    email: str
    university_id: str | None = None
    phone_last4: str | None = None
    must_change_password: bool = False
    is_active: bool = True
    archived_at: datetime | None = None
    roles: list[RoleAssignmentOut]
    roster_status: Literal["active", "inactive"] | None = None
    deactivated_at: datetime | None = None


class CourseOut(APIModel):
    id: str
    code: str
    title: str
    term: str
    track: Literal["pharmacy", "nursing", "physical_therapy"] | None = None
    status: CourseStatus
    inactivity_days: int = 7
    instructor_ids: list[str]
    rubric_file_name: str | None = None
    grading_guide: dict | None = None
    guardrail_profile: str = "practicum"
    guardrail_mode: str | None = None
    ai_assist: bool = False
    ai_provider_configured: bool = False


class CourseCreate(APIModel):
    code: str = Field(min_length=1, max_length=30)
    title: str = Field(min_length=1, max_length=200)
    term: str = Field(min_length=1, max_length=40)


class CourseStatusPatch(APIModel):
    status: CourseStatus


class InactivityDaysPatch(APIModel):
    days: int = Field(ge=1, le=90)


class CoursePolicyPatch(APIModel):
    guardrail_profile: Literal["intro_pharmacy", "practicum", "clinical_other"] | None = None
    guardrail_mode: Literal["off", "advisory", "acknowledge", "block"] | None = None
    ai_assist: bool | None = None


class PresenceIn(APIModel):
    active: bool = False


class AllergyOut(APIModel):
    id: str | None = None
    substance: str
    reaction: str | None = None
    severity: str | None = None
    category: str = "medication"


class MedicationOut(APIModel):
    id: str
    name: str
    dose: str
    route: str
    frequency: str
    sig: str | None = None
    indication: str | None = None
    adherence: str | None = None
    access_cost: str | None = None
    status: str = "active"
    prescribed: bool = False
    is_compound: bool = False
    compound_ingredients: str | None = None
    compound_vehicle: str | None = None
    compound_reason: str | None = None
    discontinued_at: datetime | None = None
    rxcui: str | None = None
    generic_name: str | None = None
    brand_names: list[str] = Field(default_factory=list)
    flags: list[dict] = Field(default_factory=list)
    reconcile_status: str | None = None
    reconcile_note: str | None = None
    reconciled_at: datetime | None = None
    reconciled_by_name: str | None = None


class MedicationReconcileWrite(APIModel):
    status: Literal["taking_as_prescribed", "taking_differently", "not_taking", "stopped"]
    note: str | None = Field(default=None, max_length=1000)


class TherapyRecordOut(APIModel):
    id: str | None = None
    encounter_id: str | None = None
    kind: str
    category: str | None = None
    label: str
    side: str | None = None
    value: str | None = None
    unit: str | None = None
    details: dict = Field(default_factory=dict)
    notes: str | None = None
    recorded_at: datetime | None = None
    recorded_by_name: str | None = None
    status: str = "recorded"


class TherapyRecordWrite(APIModel):
    kind: Literal["measure", "goal", "treatment", "plan"]
    category: str | None = Field(default=None, max_length=40)
    label: str = Field(default="", max_length=200)
    side: Literal["left", "right", "bilateral"] | None = None
    value: str | None = Field(default=None, max_length=120)
    unit: str | None = Field(default=None, max_length=40)
    details: dict = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=4000)


class TherapyGoalUpdate(APIModel):
    label: str | None = Field(default=None, max_length=200)
    details: dict = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=4000)


class ProblemOut(APIModel):
    id: str | None = None
    code: str | None = None
    description: str
    since: str | None = None


class LabOut(APIModel):
    id: str
    name: str
    value: str
    unit: str
    reference_range: str
    flag: str | None = None
    collected_at: date
    order_id: str | None = None


class VitalOut(APIModel):
    id: str | None = None
    label: str
    value: str
    recorded_at: datetime | None = None
    recorded_by_name: str | None = None
    status: str = "recorded"


class ImmunizationOut(APIModel):
    id: str | None = None
    vaccine: str
    administered_on: date | None = None
    dose: str | None = None
    notes: str | None = None
    recorded_by_name: str | None = None
    status: str = "recorded"


class ImmunizationWrite(APIModel):
    vaccine: str = Field(min_length=1, max_length=120)
    administered_on: date | None = None
    dose: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=2000)


class LungSoundOut(APIModel):
    id: str | None = None
    location: str
    finding: str
    notes: str | None = None
    recorded_at: datetime | None = None
    recorded_by_name: str | None = None
    status: str = "recorded"


class EncounterOut(APIModel):
    id: str
    type: str
    date: date


class VisitOut(APIModel):
    id: str
    type: str
    date: date
    status: str
    care_setting: str
    unit: str | None = None
    room: str | None = None
    bed: str | None = None
    chief_complaint: str = ""
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    checked_in_at: datetime | None = None
    checked_in_by_name: str | None = None
    allergies_reviewed_at: datetime | None = None
    allergies_reviewed_by_name: str | None = None
    meds_reviewed_at: datetime | None = None
    meds_reviewed_by_name: str | None = None
    current: bool = False


class VisitReviewWrite(APIModel):
    section: Literal["allergies", "medications"]


class StatusOut(APIModel):
    lifecycle: str
    encounter: str
    care_setting: str
    program: str | None = None


class InsuranceOut(APIModel):
    payer: str | None = None
    member_id: str | None = None
    group_number: str | None = None
    notes: str | None = None


class EmergencyContactOut(APIModel):
    name: str | None = None
    phone: str | None = None
    relationship: str | None = None


class PatientOut(APIModel):
    id: str
    mrn: str
    first_name: str
    last_name: str
    preferred_name: str | None = None
    portal_email: str | None = None
    dob: date
    age_years: int
    sex_at_birth: str
    pronouns: str | None = None
    course_id: str
    mode: str
    case_template_id: str
    source_patient_id: str | None = None
    owner_id: str | None = None
    owner_name: str | None = None
    is_training: bool
    practice_label: str | None = None
    chief_complaint: str
    hpi: str
    past_medical_history: str = ""
    status: StatusOut
    allergies: list[AllergyOut]
    medications: list[MedicationOut]
    problems: list[ProblemOut]
    labs: list[LabOut]
    vitals: list[VitalOut]
    lung_sounds: list[LungSoundOut] = []
    immunizations: list[ImmunizationOut] = []
    therapy_records: list[TherapyRecordOut] = []
    family_history: str
    surgical_history: str
    social_history: str
    encounter: EncounterOut
    visits: list[VisitOut] = []
    insurance: InsuranceOut
    emergency_contact: EmergencyContactOut
    code_status: str | None = None
    advance_directive_notes: str | None = None
    hipaa_on_file: bool = False
    hipaa_signed_at: datetime | None = None
    hipaa_note: str | None = None
    section_locks: dict[str, bool] = {}
    prefill_sections: list[str] = []
    unit: str | None = None
    room: str | None = None
    bed: str | None = None
    has_photo: bool = False
    simulation_phase: str | None = None
    viewer_station: str | None = None
    graded: bool = False


class LatestNote(APIModel):
    status: str
    updated_at: datetime


class PatientRowOut(APIModel):
    patient: PatientOut
    owner_name: str | None = None
    latest_note: LatestNote | None = None
    open_flag_count: int = 0


class StatusPatch(APIModel):
    lifecycle: str | None = None
    encounter: str | None = None
    care_setting: str | None = None
    program: str | None = None


class AssignCase(APIModel):
    source_patient_id: uuid.UUID
    owner_id: uuid.UUID


class StartSimulation(APIModel):
    nurse_id: uuid.UUID
    pharmacist_id: uuid.UUID | None = None
    provider_id: uuid.UUID | None = None


class ChartPresence(APIModel):
    user_id: str
    name: str
    station: str | None = None
    last_seen_at: datetime


class IcdCode(APIModel):
    code: str
    label: str
    rationale: str = ""


class ExpectedCptCode(APIModel):
    code: str
    label: str


class CptSelection(APIModel):
    code: str
    label: str
    diagnosis_codes: list[str] = Field(default_factory=list)


class NoteCommentOut(APIModel):
    id: str
    author_id: str
    author_name: str
    body: str
    kind: str
    section_id: str | None = None
    created_at: datetime


class SectionCommentIn(APIModel):
    section_id: str | None = Field(default=None, max_length=10)
    body: str = Field(min_length=1)


class AddendumOut(APIModel):
    id: str
    author_name: str
    body: str
    created_at: datetime
    by_instructor: bool = False


class NoteOut(APIModel):
    id: str
    patient_id: str
    encounter_id: str
    template_id: str
    author_id: str
    author_name: str
    author_discipline: str
    mode: str
    kind: str = "visit"
    status: str
    version: int
    content: dict[str, str]
    diagnoses: list[IcdCode]
    cpt_codes: list[CptSelection] = Field(default_factory=list)
    body_locked: bool = False
    sensitivity: str = "standard"
    rubric_scores: dict | None = None
    routed_to_id: str | None = None
    created_at: datetime
    updated_at: datetime
    signed_at: datetime | None = None
    cosigned_at: datetime | None = None
    cosigned_by_name: str | None = None
    feedback: list[NoteCommentOut]
    addenda: list[AddendumOut]


class DraftCreate(APIModel):
    template_id: str = Field(min_length=1, max_length=40)
    discipline: DisciplineCode
    kind: Literal["visit", "clarification"] = "visit"


class DraftPatch(APIModel):
    expected_version: int
    template_id: str | None = Field(default=None, max_length=40)
    content: dict[str, str] | None = None
    diagnoses: list[IcdCode] | None = None
    cpt_codes: list[CptSelection] | None = None
    routed_to_id: uuid.UUID | None = None


class SignRequest(APIModel):
    expected_version: int


class CommentBody(APIModel):
    comment: str = ""


class RubricCriterionIn(APIModel):
    id: str | None = Field(default=None, max_length=16)
    label: str = Field(max_length=200)
    detail: str = Field(default="", max_length=2000)
    max_points: int | None = None


class RubricCriteriaIn(APIModel):
    criteria: list[RubricCriterionIn] = Field(max_length=60)


class AddendumBody(APIModel):
    body: str = Field(min_length=1)


class QueueItemOut(APIModel):
    note: NoteOut
    patient: PatientOut


class GradeCriterionOut(APIModel):
    id: str
    label: str
    score: float | None = None
    max_points: float | None = None
    feedback: str = ""


class MyGradeOut(APIModel):
    """One row of a student's gradebook: an assigned chart or simulation and its latest note.

    Scores appear only once the note is co-signed. A row without a note is an
    assignment the student has not started.
    """

    note: NoteOut | None = None
    patient_id: str = ""
    patient_name: str
    patient_mrn: str
    mode: str = "assessment"
    status: str = "not_started"
    visit_type: str | None = None
    reason: str | None = None
    assigned_at: datetime | None = None
    points_possible: float | None = None
    released: bool
    total: float | None = None
    max_total: float | None = None
    overall_feedback: str | None = None
    criteria: list[GradeCriterionOut] = []


class AppointmentOut(APIModel):
    id: str
    patient_id: str
    when: datetime
    kind: str
    with_whom: str
    status: str = "scheduled"
    notes: str | None = None
    created_by_name: str | None = None


class AppointmentWrite(APIModel):
    when: datetime
    kind: str = Field(min_length=1, max_length=120)
    with_whom: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


class AppointmentPatch(APIModel):
    when: datetime | None = None
    kind: str | None = Field(default=None, min_length=1, max_length=120)
    with_whom: str | None = Field(default=None, min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    status: Literal["scheduled", "completed", "cancelled", "no_show"] | None = None


class ReferralOut(APIModel):
    id: str
    patient_id: str
    to_discipline: str
    reason: str
    urgency: str
    created_by_name: str
    created_at: datetime
    status: str = "sent"
    response_note: str | None = None
    responded_by_name: str | None = None
    responded_at: datetime | None = None
    patient_name: str | None = None
    patient_mrn: str | None = None


class ReferralUpdate(APIModel):
    status: Literal["accepted", "scheduled", "completed", "declined"]
    note: str | None = Field(default=None, max_length=2000)


class ReferralCreate(APIModel):
    to_discipline: DisciplineCode
    reason: str = Field(min_length=1)
    urgency: Literal["routine", "urgent"]


class RosterRowIn(APIModel):
    full_name: str
    email: str
    university_id: str
    problem: str | None = None


class RosterImport(APIModel):
    discipline: DisciplineCode
    rows: list[RosterRowIn]
    role: Literal["student", "instructor", "course_coordinator"] = "student"


class TempPassword(APIModel):
    email: str
    password: str


class RosterImportResult(APIModel):
    added: int
    already_enrolled: int
    reactivated: int = 0
    temporary_passwords: list[TempPassword] = []


class EnrollmentCreate(APIModel):
    user_id: uuid.UUID
    role: Literal["student", "instructor", "course_coordinator"]
    discipline: DisciplineCode


class CaseAllergyIn(APIModel):
    substance: str = ""
    reaction: str | None = None
    severity: str | None = None
    category: str | None = None


class CaseMedicationIn(APIModel):
    name: str = ""
    dose: str = ""
    route: str = ""
    frequency: str = ""
    indication: str | None = None
    adherence: str | None = None
    access_cost: str | None = None
    prescribed: bool = False
    is_compound: bool = False
    compound_ingredients: str | None = None
    compound_vehicle: str | None = None
    compound_reason: str | None = None


class CaseProblemIn(APIModel):
    code: str | None = None
    description: str = ""
    since: str | None = None


class CaseLabIn(APIModel):
    name: str = ""
    value: str = ""
    unit: str = ""
    reference_range: str = ""
    flag: str | None = None
    collected_at: date | None = None


class CaseVitalIn(APIModel):
    label: str = ""
    value: str = ""


class CaseImmunizationIn(APIModel):
    vaccine: str = ""
    administered_on: date | None = None
    dose: str | None = None
    notes: str | None = None


class CaseLungSoundIn(APIModel):
    location: str = ""
    finding: str = ""
    notes: str | None = None


class CaseIn(APIModel):
    first_name: str
    last_name: str
    preferred_name: str | None = None
    portal_email: str | None = Field(default=None, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    dob: date
    sex_at_birth: str
    pronouns: str | None = None
    chief_complaint: str = ""
    hpi: str = ""
    past_medical_history: str = ""
    surgical_history: str = ""
    family_history: str = ""
    social_history: str = ""
    insurance_payer: str | None = None
    insurance_member_id: str | None = None
    insurance_group_number: str | None = None
    insurance_notes: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    emergency_contact_relationship: str | None = None
    code_status: str | None = None
    advance_directive_notes: str | None = None
    hipaa_on_file: bool = False
    hipaa_note: str | None = None
    encounter_type: str = "Office visit"
    care_setting: str = "Outpatient"
    lifecycle: str = "Active"
    encounter_status: str = "Scheduled"
    program: str | None = None
    allergies: list[CaseAllergyIn] = []
    medications: list[CaseMedicationIn] = []
    problems: list[CaseProblemIn] = []
    labs: list[CaseLabIn] = []
    vitals: list[CaseVitalIn] = []
    lung_sounds: list[CaseLungSoundIn] = []
    immunizations: list[CaseImmunizationIn] = []
    section_locks: dict[str, bool] | None = None
    prefill_sections: list[str] | None = None
    unit: str | None = None
    room: str | None = None
    bed: str | None = None


class PlantedTrigger(APIModel):
    finding: str = ""
    explanation: str = ""


class CaseOut(PatientOut):
    created_by_name: str | None = None
    updated_at: datetime
    grading_guide: dict | None = None
    triggers: list[PlantedTrigger] = []


class TriggersIn(APIModel):
    triggers: list[PlantedTrigger] = []


class TriggersOut(APIModel):
    triggers: list[PlantedTrigger] = []


class CaseCopyIn(APIModel):
    course_id: uuid.UUID


class AnswerDiagnosis(APIModel):
    rank: int = 0
    code: str = ""
    label: str = ""
    rationale: str = ""


class AnswerKeyIn(APIModel):
    diagnoses: list[AnswerDiagnosis] = []
    expected_cpt_codes: list[ExpectedCptCode] = Field(default_factory=list)
    plan_points: list[str] = []
    rationale: str = ""


class AnswerKeyOut(APIModel):
    diagnoses: list[AnswerDiagnosis] = []
    expected_cpt_codes: list[ExpectedCptCode] = Field(default_factory=list)
    plan_points: list[str] = []
    rationale: str = ""
    updated_at: datetime | None = None


class AuditOut(APIModel):
    id: str
    timestamp: datetime
    actor_id: str
    actor_name: str
    action: str
    entity: str
    record: str | None = None
    result: str
    detail: str | None = None


class AllergyWrite(APIModel):
    substance: str = ""
    reaction: str | None = None
    severity: str | None = None
    category: str = "medication"


class MedicationWrite(APIModel):
    name: str = ""
    dose: str = ""
    route: str = ""
    frequency: str = ""
    indication: str | None = None
    adherence: str | None = None
    access_cost: str | None = None
    prescribed: bool = False
    is_compound: bool = False
    compound_ingredients: str | None = None
    compound_vehicle: str | None = None
    compound_reason: str | None = None
    rxcui: str | None = None
    generic_name: str | None = None
    brand_names: list[str] = Field(default_factory=list)
    acknowledged_flags: list[str] = Field(default_factory=list)
    clear_flags: bool = False


class SuggestIn(APIModel):
    section_id: str = Field(min_length=1, max_length=40)


class DoseCheckIn(APIModel):
    text: str = Field(default="", max_length=20000)
    acknowledged_flags: list[str] = Field(default_factory=list)


class DoseFlagOut(APIModel):
    code: str
    message: str


class DoseCheckOut(APIModel):
    flags: list[DoseFlagOut]
    blocked: bool = False
    needs_acknowledgement: bool = False


class VitalWrite(APIModel):
    label: str
    value: str


class LungSoundWrite(APIModel):
    location: str
    finding: str
    notes: str | None = None


class LabWrite(APIModel):
    name: str
    value: str = ""
    unit: str = ""
    reference_range: str = ""
    flag: str | None = None
    collected_at: date


class ProblemWrite(APIModel):
    code: str | None = None
    description: str
    since: str | None = None


class HistoryWrite(APIModel):
    section: Literal["medical_history", "surgical_history", "chief_complaint"]
    value: str = ""


class PlacementWrite(APIModel):
    unit: str | None = None
    room: str | None = None
    bed: str | None = None


class AdministerWrite(APIModel):
    dose_given: str = ""


class AdministrationReview(APIModel):
    decision: Literal["accepted", "needs_follow_up"]
    comment: str = ""


class ClinicalOrderCreate(APIModel):
    kind: Literal["lab", "procedure"]
    name: str = Field(min_length=1, max_length=120)
    priority: Literal["routine", "stat"] = "routine"
    specimen: str | None = None
    instructions: str | None = None


class ClinicalOrderUpdate(APIModel):
    name: str | None = Field(default=None, max_length=120)
    priority: Literal["routine", "stat"] | None = None
    specimen: str | None = None
    instructions: str | None = None
    status: Literal["ordered", "cancelled"] | None = None


class ClinicalOrderOut(APIModel):
    id: str
    patient_id: str
    encounter_id: str | None = None
    kind: Literal["lab", "procedure"]
    name: str
    priority: Literal["routine", "stat"]
    specimen: str | None = None
    instructions: str | None = None
    status: Literal["ordered", "resulted", "cancelled"]
    ordered_by_name: str
    ordered_at: datetime
    updated_at: datetime | None = None
    resulted_at: datetime | None = None
    resulted_by_name: str | None = None


class OrderResultWrite(APIModel):
    """One analyte reported back on a lab order. Several analytes = several calls (e.g. a BMP)."""

    name: str | None = Field(default=None, max_length=120)
    value: str = Field(min_length=1, max_length=40)
    unit: str = Field(default="", max_length=40)
    reference_range: str = Field(default="", max_length=40)
    flag: Literal["H", "L", ""] | None = None
    collected_at: date
    final: bool = True


class MedicationOrderCreate(APIModel):
    medication_id: uuid.UUID
    quantity: str | None = None


class MedicationOrderReview(APIModel):
    decision: Literal["verify", "hold", "release", "resubmit"]
    comment: str = ""


class MedicationOrderOut(APIModel):
    id: str
    medication_id: str
    name: str
    dose: str
    route: str
    frequency: str
    sig: str | None = None
    quantity: str | None = None
    status: str
    submitted_by_name: str
    submitted_at: datetime
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_comment: str | None = None
    is_compound: bool = False


class ScoreCriterion(APIModel):
    id: str
    score: float | None = None
    feedback: str = ""
    max_points: float | None = None


class ScoreWrite(APIModel):
    criteria: list[ScoreCriterion] = []
    overall_feedback: str = ""


class PortalAccess(APIModel):
    email: str
    full_name: str
    patient_id: uuid.UUID


class PhotoIn(APIModel):
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    data: str = Field(min_length=1)


class PhotoOut(APIModel):
    content_type: str
    data: str


class TemplateFieldIn(APIModel):
    id: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=120)
    kind: Literal["text", "textarea", "icd10", "medrec"]


class TemplateSectionIn(APIModel):
    id: str = Field(min_length=1, max_length=10)
    title: str = Field(min_length=1, max_length=80)
    fields: list[TemplateFieldIn] = Field(min_length=1, max_length=12)


class NoteTemplateIn(APIModel):
    name: str = Field(min_length=1, max_length=120)
    discipline: DisciplineCode
    course_id: uuid.UUID | None = None
    sensitive: bool = False
    sensitivity: Literal["standard", "psychiatry", "protected"] | None = None
    sections: list[TemplateSectionIn] = Field(min_length=1, max_length=12)


class NoteTemplateOut(APIModel):
    id: str
    name: str
    discipline: str
    scope: Literal["shared", "course"]
    sensitive: bool = False
    sensitivity: str = "standard"
    sections: list[TemplateSectionIn]


class SimLabRoomOut(APIModel):
    id: uuid.UUID
    number: str
    label: str
    kind: str
    bed_count: int
    timing: str
    sort_order: int
    map_x: int
    map_y: int
    map_w: int
    map_h: int
    soft_capacity: int | None = None
    bed_options: list[str] = []
    archived_at: datetime | None = None


class SimLabAssignmentWrite(APIModel):
    user_id: uuid.UUID
    room_id: uuid.UUID
    session_date: date
    bed: str | None = None
    role_label: str | None = None
    time_block: str | None = None


class SimLabAssignmentOut(APIModel):
    id: uuid.UUID
    course_id: uuid.UUID
    user_id: uuid.UUID
    student_name: str
    room: SimLabRoomOut
    session_date: date
    bed: str | None = None
    role_label: str | None = None
    time_block: str | None = None
    assigned_by_name: str
    created_at: datetime
