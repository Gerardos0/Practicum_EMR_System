import { describe, expect, it } from "vitest";
import type { ClinicalOrderRecord } from "../../api/chart";
import type { ClinicalNote, EncounterStatus, Patient, TherapyRecord, Visit } from "../../types";
import { primaryAction, resolveOfficeVisit } from "./officeVisit";

/** Class charts have no check-in: the visit opens when the case is assigned and starts In progress. */
const OPENED = "2026-12-01T16:00:00Z";
const LATER = "2026-12-01T16:10:00Z";
const EARLIER = "2026-11-20T09:00:00Z";

function visit(status: EncounterStatus, overrides: Partial<Visit> = {}): Visit {
  return {
    id: "v1", type: "Office visit", date: "2026-12-01", status, careSetting: "Outpatient", chiefComplaint: "Dysuria",
    current: true, openedAt: OPENED, checkedInAt: null,
    ...overrides,
  };
}

function patient(status: EncounterStatus = "In progress", overrides: Partial<Patient> = {}, visitOverrides: Partial<Visit> = {}): Patient {
  return {
    id: "p1", mrn: "TR-1", firstName: "Maya", lastName: "Chen", mode: "assessment",
    allergies: [], medications: [], problems: [], labs: [], vitals: [],
    status: { lifecycle: "Active", encounter: status, careSetting: "Outpatient" },
    encounter: { id: "v1", type: "Office visit", date: "2026-12-01" },
    visits: [visit(status, visitOverrides)],
    ...overrides,
  } as unknown as Patient;
}

function note(status: ClinicalNote["status"], content: Record<string, string> = { subjective: "Burning" }): ClinicalNote {
  return {
    id: "n1", patientId: "p1", encounterId: "v1", templateId: "pharmacy_soap", authorId: "s1", authorName: "Maria",
    authorDiscipline: "pharmacy", mode: "assessment", kind: "visit", status, version: 1, content, diagnoses: [],
    routedToId: "i1", createdAt: LATER, updatedAt: LATER, feedback: [], addenda: [],
  } as ClinicalNote;
}

function order(status: ClinicalOrderRecord["status"], kind: ClinicalOrderRecord["kind"] = "lab"): ClinicalOrderRecord {
  return {
    id: `o-${status}-${kind}`, patientId: "p1", encounterId: "v1", kind, name: "Urinalysis", priority: "routine",
    status, orderedByName: "Maria", orderedAt: LATER,
  };
}

function therapy(kind: TherapyRecord["kind"], extra: Partial<TherapyRecord> = {}): TherapyRecord {
  return { id: `t-${kind}-${extra.label ?? ""}`, encounterId: "v1", kind, label: kind, details: {}, recordedAt: LATER, status: "recorded", ...extra };
}

const reviewed = { allergiesReviewedAt: LATER, medsReviewedAt: LATER };
const pharmacy = { ordersEnabled: true, track: "pharmacy" as const, instructorName: (id?: string) => (id === "i1" ? "Joe Mota" : undefined) };
const pt = { ordersEnabled: false, track: "physical_therapy" as const };

describe("class visit (no check-in, rooming or checkout)", () => {
  it("pharmacy: medication history, orders, monitoring, note, sign, follow-up", () => {
    const view = resolveOfficeVisit(patient(), [], [], pharmacy);
    expect(view.steps.map((s) => s.id)).toEqual(["intake", "orders", "results", "note", "sign", "followup"]);
    expect(view.steps[0].label).toBe("Medication history");
    expect(view.steps.find((s) => s.id === "results")?.label).toBe("Monitoring");
    expect(view.current).toBe("intake");
  });

  it("a general course has no orders unless asked", () => {
    const view = resolveOfficeVisit(patient(), [], [], { ordersEnabled: false });
    expect(view.steps.map((s) => s.id)).toEqual(["intake", "note", "sign", "followup"]);
  });

  it("intake counts only vitals taken since the visit opened, and both reviews", () => {
    const old = { label: "BP", value: "130/80", recordedAt: EARLIER, status: "recorded" as const };
    const view = resolveOfficeVisit(patient("In progress", { vitals: [old] }), [], [], pharmacy);
    expect(view.rooming.vitals).toBe(0);
    expect(view.steps[0].state).toBe("current");
    const action = primaryAction(view, "intake", true);
    expect(action).toMatchObject({ kind: "goto", step: "orders", hint: expect.stringContaining("record at least one vital") });

    const fresh = { label: "BP", value: "118/76", recordedAt: LATER, status: "recorded" as const };
    const ready = resolveOfficeVisit(patient("In progress", { vitals: [old, fresh] }, reviewed), [], [], pharmacy);
    expect(ready.rooming).toMatchObject({ vitals: 1, allergiesReviewed: true, medsReviewed: true });
    expect(ready.steps[0]).toMatchObject({ state: "done", summary: "1 vital · medication history complete" });
    expect(ready.current).toBe("note");
    expect(primaryAction(ready, "intake", true)).toMatchObject({ kind: "goto", hint: undefined });
  });

  it("orders and results are optional and never hold the visit", () => {
    const view = resolveOfficeVisit(patient(), [], [order("ordered"), order("cancelled")], pharmacy);
    const byId = Object.fromEntries(view.steps.map((s) => [s.id, s]));
    expect(byId.orders).toMatchObject({ state: "done", summary: "1 order placed", optional: true });
    expect(byId.results).toMatchObject({ state: "waiting", summary: "1 pending" });
    const resulted = resolveOfficeVisit(patient(), [], [order("resulted")], pharmacy);
    expect(resulted.steps.find((s) => s.id === "results")?.summary).toBe("All resulted");
  });

  it("note and sign follow the note's status", () => {
    const ready = { ...reviewed };
    const start = resolveOfficeVisit(patient("In progress", { vitals: [{ label: "BP", value: "1", recordedAt: LATER, status: "recorded" }] }, ready), [], [], pharmacy);
    expect(primaryAction(start, "note", true)).toMatchObject({ kind: "note", label: "Start note" });

    const draft = resolveOfficeVisit(patient(), [note("draft")], [], pharmacy);
    expect(draft.steps.find((s) => s.id === "note")?.summary).toBe("Draft saved");
    expect(primaryAction(draft, "sign", true)).toMatchObject({ kind: "note", label: "Open note to sign" });

    const pending = resolveOfficeVisit(patient(), [note("pending_review")], [], pharmacy);
    expect(pending.steps.find((s) => s.id === "sign")).toMatchObject({ state: "done", summary: "Waiting on Joe Mota" });
    expect(primaryAction(pending, "followup", true)).toMatchObject({ kind: "none", label: "Waiting on your instructor" });

    const returned = resolveOfficeVisit(patient(), [note("returned")], [], pharmacy);
    expect(returned.steps.find((s) => s.id === "note")?.state).toBe("attention");
    expect(primaryAction(returned, "note", true)).toMatchObject({ label: "Revise returned note" });
  });

  it("a viewer who can't chart only moves between steps", () => {
    const view = resolveOfficeVisit(patient(), [], [], pharmacy);
    expect(primaryAction(view, "note", false)).toMatchObject({ kind: "goto", step: "sign" });
  });

  it("a closed visit is read-only", () => {
    const done = resolveOfficeVisit(patient("Checked out"), [note("cosigned")], [], pharmacy);
    expect(done.finished).toBe(true);
    expect(primaryAction(done, "note", true).kind).toBe("goto");
  });
});

describe("physical therapy", () => {
  it("measures, sets goals and a plan, and treats instead of ordering", () => {
    const fresh = resolveOfficeVisit(patient(), [], [], pt);
    expect(fresh.steps.map((s) => s.id)).toEqual(["intake", "measures", "goals", "treatment", "note", "sign", "followup"]);
    expect(fresh.steps[0].label).toBe("Intake");
    expect(primaryAction(fresh, "intake", true)).toMatchObject({ hint: expect.stringContaining("record a pain rating") });

    const painOnly = resolveOfficeVisit(
      patient("In progress", { therapyRecords: [therapy("measure", { category: "pain", label: "Pain at rest (NPRS)", value: "4" })] }, reviewed),
      [], [], pt,
    );
    expect(painOnly.rooming.pain).toBe(true);
    expect(painOnly.steps[0].state).toBe("done");

    const records = [
      therapy("measure", { category: "pain", label: "Pain", value: "6" }),
      therapy("measure", { category: "rom", label: "Knee flexion (AROM)", value: "0-95" }),
      therapy("goal", { label: "Stairs", details: { term: "short", progress: "progressing" } }),
      therapy("plan", { label: "Plan of care", details: { frequency: "2x/week", durationWeeks: 6 } }),
      therapy("treatment", { label: "Ther ex", details: { minutes: 23, timed: true } }),
    ];
    const working = resolveOfficeVisit(patient("In progress", { therapyRecords: records }, reviewed), [], [], pt);
    const byId = Object.fromEntries(working.steps.map((s) => [s.id, s]));
    expect(byId.measures.state).toBe("done");
    expect(byId.goals.state).toBe("done");
    expect(byId.goals.summary).toContain("2x/week");
    expect(byId.treatment.summary).toBe("23 min · 2 timed units");
    expect(working.current).toBe("note");
  });

  it("a goal without a plan of care keeps the step open", () => {
    const view = resolveOfficeVisit(
      patient("In progress", { therapyRecords: [therapy("measure", { category: "pain", value: "4" }), therapy("measure", { category: "mmt", value: "4/5" }), therapy("goal", { details: { term: "long" } })] }, reviewed),
      [], [], pt,
    );
    expect(view.current).toBe("goals");
    expect(view.steps.find((s) => s.id === "goals")?.summary).toContain("no plan of care");
  });
});
