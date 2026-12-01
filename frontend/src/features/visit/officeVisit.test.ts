import { describe, expect, it } from "vitest";
import type { ClinicalOrderRecord } from "../../api/chart";
import type { ClinicalNote, EncounterStatus, Patient, TherapyRecord, Visit } from "../../types";
import { primaryAction, resolveOfficeVisit } from "./officeVisit";

const CHECKED_IN = "2026-12-01T16:00:00Z";

function visit(status: EncounterStatus, overrides: Partial<Visit> = {}): Visit {
  return {
    id: "v1", type: "Office visit", date: "2026-12-01", status, careSetting: "Outpatient", chiefComplaint: "Dysuria",
    current: true, checkedInAt: status === "Scheduled" ? null : CHECKED_IN, checkedInByName: "Maria Gonzalez",
    ...overrides,
  };
}

function patient(status: EncounterStatus, overrides: Partial<Patient> = {}, visitOverrides: Partial<Visit> = {}): Patient {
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
    routedToId: "i1", createdAt: CHECKED_IN, updatedAt: CHECKED_IN, feedback: [], addenda: [],
  } as ClinicalNote;
}

function order(status: ClinicalOrderRecord["status"], kind: ClinicalOrderRecord["kind"] = "lab"): ClinicalOrderRecord {
  return {
    id: `o-${status}-${kind}`, patientId: "p1", encounterId: "v1", kind, name: "Urinalysis", priority: "routine",
    status, orderedByName: "Maria", orderedAt: CHECKED_IN,
  };
}

const opts = { ordersEnabled: true, instructorName: (id?: string) => (id === "i1" ? "Joe Mota" : undefined) };

describe("resolveOfficeVisit", () => {
  it("starts at check-in for a scheduled visit", () => {
    const view = resolveOfficeVisit(patient("Scheduled"), [], [], opts);
    expect(view.current).toBe("checkin");
    expect(view.steps.map((s) => s.id)).toEqual(["checkin", "rooming", "orders", "results", "note", "sign", "checkout"]);
    expect(primaryAction(view, "checkin", true)).toMatchObject({ kind: "advance", to: "Checked in" });
  });

  it("hides orders and results for courses without orders", () => {
    const view = resolveOfficeVisit(patient("Scheduled"), [], [], { ordersEnabled: false });
    expect(view.steps.map((s) => s.id)).toEqual(["checkin", "rooming", "note", "sign", "checkout"]);
  });

  it("holds rooming until vitals from this visit and both reviews are in", () => {
    const old = { label: "BP", value: "120/80", recordedAt: "2026-11-01T10:00:00Z" };
    const view = resolveOfficeVisit(patient("Checked in", { vitals: [old] }), [], [], opts);
    expect(view.current).toBe("rooming");
    expect(view.rooming.vitals).toBe(0);
    const action = primaryAction(view, "rooming", true);
    expect(action).toMatchObject({ kind: "advance", to: "Roomed" });
    expect(action.kind === "advance" && action.disabledReason).toContain("record at least one vital");

    const ready = resolveOfficeVisit(
      patient(
        "Checked in",
        { vitals: [old, { label: "BP", value: "118/76", recordedAt: "2026-12-01T16:05:00Z" }] },
        { allergiesReviewedAt: CHECKED_IN, medsReviewedAt: CHECKED_IN },
      ),
      [], [], opts,
    );
    expect(ready.rooming).toMatchObject({ vitals: 1, allergiesReviewed: true, medsReviewed: true });
    const go = primaryAction(ready, "rooming", true);
    expect(go.kind === "advance" && go.disabledReason).toBeUndefined();
  });

  it("asks to start the visit once roomed, then moves to the note; orders never block", () => {
    const roomed = resolveOfficeVisit(patient("Roomed"), [], [], opts);
    expect(roomed.current).toBe("note");
    expect(primaryAction(roomed, "orders", true)).toMatchObject({ kind: "advance", to: "In progress" });

    const started = resolveOfficeVisit(patient("In progress"), [], [order("ordered")], opts);
    expect(started.steps.find((s) => s.id === "orders")?.state).toBe("done");
    expect(started.steps.find((s) => s.id === "results")).toMatchObject({ state: "waiting", summary: "1 pending" });
    expect(started.current).toBe("note");
    expect(primaryAction(started, "note", true)).toMatchObject({ kind: "note", label: "Start note" });
  });

  it("ignores cancelled orders and counts results once resulted", () => {
    const view = resolveOfficeVisit(patient("In progress"), [], [order("cancelled"), order("resulted")], opts);
    expect(view.visitOrders).toHaveLength(1);
    expect(view.steps.find((s) => s.id === "results")).toMatchObject({ state: "done", summary: "All resulted" });
  });

  it("tracks the note through draft, routing, return and co-signature", () => {
    const draft = resolveOfficeVisit(patient("In progress"), [note("draft")], [], opts);
    expect(draft.steps.find((s) => s.id === "note")?.summary).toBe("Draft saved");
    expect(draft.current).toBe("sign");
    expect(primaryAction(draft, "sign", true)).toMatchObject({ kind: "note", label: "Open note to sign" });

    const pending = resolveOfficeVisit(patient("In progress"), [note("pending_review")], [], opts);
    expect(pending.steps.find((s) => s.id === "sign")?.summary).toBe("Waiting on Joe Mota");
    expect(pending.current).toBe("checkout");
    expect(pending.checkoutBlocker).toContain("co-signs");
    expect(primaryAction(pending, "checkout", true)).toMatchObject({ kind: "advance", disabledReason: expect.stringContaining("co-signs") });

    const returned = resolveOfficeVisit(patient("In progress"), [note("returned")], [], opts);
    expect(returned.current).toBe("note");
    expect(returned.steps.find((s) => s.id === "note")?.state).toBe("attention");
    expect(primaryAction(returned, "note", true)).toMatchObject({ label: "Revise returned note" });

    const cosigned = resolveOfficeVisit(patient("In progress"), [note("cosigned")], [], opts);
    expect(cosigned.checkoutBlocker).toBeNull();
    expect(primaryAction(cosigned, "checkout", true)).toMatchObject({ kind: "advance", to: "Checked out" });
  });

  it("lets a practice visit check out after signing without co-signature", () => {
    const view = resolveOfficeVisit(patient("In progress", { mode: "practice" }), [note("signed")], [], opts);
    expect(view.steps.find((s) => s.id === "sign")?.label).toBe("Sign");
    expect(view.checkoutBlocker).toBeNull();
  });

  it("finishes after checkout and only reads for reviewers", () => {
    const done = resolveOfficeVisit(patient("Checked out"), [note("cosigned")], [], opts);
    expect(done.finished).toBe(true);
    expect(done.steps.every((s) => s.optional || s.state === "done")).toBe(true);
    const viewer = resolveOfficeVisit(patient("Scheduled"), [], [], opts);
    expect(primaryAction(viewer, "checkin", false).kind).toBe("none");
  });
});

const LATER = "2026-12-01T16:10:00Z";

function therapy(kind: TherapyRecord["kind"], extra: Partial<TherapyRecord> = {}): TherapyRecord {
  return { id: `t-${kind}-${extra.label ?? ""}`, encounterId: "v1", kind, label: kind, details: {}, recordedAt: LATER, status: "recorded", ...extra };
}

describe("discipline tracks", () => {
  it("pharmacy runs a medication history and calls results monitoring", () => {
    const view = resolveOfficeVisit(patient("Checked in"), [], [], { ordersEnabled: false, track: "pharmacy" });
    expect(view.steps.map((s) => s.id)).toEqual(["checkin", "rooming", "orders", "results", "note", "sign", "checkout"]);
    expect(view.steps.find((s) => s.id === "rooming")?.label).toBe("Medication history");
    expect(view.steps.find((s) => s.id === "results")?.label).toBe("Monitoring");
    const action = primaryAction(view, "rooming", true);
    expect(action).toMatchObject({ label: "Finish medication history", disabledReason: expect.stringContaining("complete the medication history") });
  });

  it("physical therapy measures, sets goals and a plan, and treats instead of ordering", () => {
    const fresh = resolveOfficeVisit(patient("Checked in"), [], [], { ordersEnabled: false, track: "physical_therapy" });
    expect(fresh.steps.map((s) => s.id)).toEqual(["checkin", "rooming", "measures", "goals", "treatment", "note", "sign", "checkout"]);
    expect(fresh.steps.find((s) => s.id === "rooming")?.label).toBe("Intake");
    expect(primaryAction(fresh, "rooming", true)).toMatchObject({ disabledReason: expect.stringContaining("record a pain rating") });

    const painOnly = resolveOfficeVisit(
      patient("Checked in", { therapyRecords: [therapy("measure", { category: "pain", label: "Pain at rest (NPRS)", value: "4" })] }, { allergiesReviewedAt: LATER, medsReviewedAt: LATER }),
      [], [], { ordersEnabled: false, track: "physical_therapy" },
    );
    expect(painOnly.rooming.pain).toBe(true);
    expect(primaryAction(painOnly, "rooming", true)).toMatchObject({ kind: "advance", to: "Roomed", disabledReason: undefined });

    const records = [
      therapy("measure", { category: "rom", label: "Knee flexion (AROM)", value: "0-95" }),
      therapy("goal", { label: "Stairs", details: { term: "short", progress: "progressing" } }),
      therapy("plan", { label: "Plan of care", details: { frequency: "2x/week", durationWeeks: 6 } }),
      therapy("treatment", { label: "Ther ex", details: { minutes: 23, timed: true } }),
    ];
    const working = resolveOfficeVisit(patient("In progress", { therapyRecords: records }), [], [], { ordersEnabled: false, track: "physical_therapy" });
    const byId = Object.fromEntries(working.steps.map((s) => [s.id, s]));
    expect(byId.measures.state).toBe("done");
    expect(byId.goals.state).toBe("done");
    expect(byId.goals.summary).toContain("2x/week");
    expect(byId.treatment.summary).toBe("23 min · 2 timed units");
    expect(working.current).toBe("note");
    expect(primaryAction(resolveOfficeVisit(patient("Roomed"), [], [], { ordersEnabled: false, track: "physical_therapy" }), "measures", true))
      .toMatchObject({ kind: "advance", to: "In progress" });
  });

  it("a goal without a plan of care keeps the step open", () => {
    const view = resolveOfficeVisit(
      patient("In progress", { therapyRecords: [therapy("measure", { category: "mmt", value: "4/5" }), therapy("goal", { details: { term: "long" } })] }),
      [], [], { ordersEnabled: false, track: "physical_therapy" },
    );
    expect(view.current).toBe("goals");
    expect(view.steps.find((s) => s.id === "goals")?.summary).toContain("no plan of care");
  });
});
