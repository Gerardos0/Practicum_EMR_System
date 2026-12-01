import { describe, expect, it } from "vitest";
import type { ClinicalNote, Patient } from "../../types";
import { patientChartPath, resolveVisitProgress, simulationNoteAction } from "./simulation";

function patient(overrides: Partial<Patient> = {}): Patient {
  return {
    id: "p1",
    mrn: "SIM-10001",
    firstName: "Maya",
    lastName: "Chen",
    dob: "1990-01-01",
    ageYears: 36,
    sexAtBirth: "Female",
    courseId: "c1",
    mode: "simulation",
    simulationPhase: "waiting_vitals",
    viewerStation: "nurse",
    ownerId: null,
    chiefComplaint: "Headache",
    hpi: "",
    pastMedicalHistory: "",
    familyHistory: "",
    surgicalHistory: "",
    socialHistory: "",
    allergies: [],
    medications: [],
    problems: [],
    labs: [],
    vitals: [],
    status: {
      lifecycle: "Active",
      encounter: "Checked in",
      careSetting: "Outpatient",
    },
    encounter: {
      id: "e1",
      type: "Office visit",
      date: "2026-11-30",
      status: "Checked in",
      careSetting: "Outpatient",
      chiefComplaint: "Headache",
    },
    ...overrides,
  } as Patient;
}

function note(overrides: Partial<ClinicalNote> = {}): ClinicalNote {
  return {
    id: "n1",
    patientId: "p1",
    authorId: "u1",
    status: "draft",
    kind: "visit",
    templateId: "pharmacy_mtm",
    content: {},
    diagnoses: [],
    version: 1,
    updatedAt: "2026-11-30T12:00:00Z",
    mode: "simulation",
    ...overrides,
  } as ClinicalNote;
}

describe("patientChartPath", () => {
  it("routes simulations to Visit Mode", () => {
    expect(patientChartPath(patient())).toBe("/simulations/p1");
    expect(patientChartPath(patient({ mode: "assessment" }))).toBe("/patients/p1");
  });
});

describe("resolveVisitProgress", () => {
  it("starts on review, then vitals while waiting", () => {
    const first = resolveVisitProgress(patient(), [], "u1");
    expect(first.current).toBe("review");
    expect(first.cta?.action).toBe("mark-reviewed");

    const afterReview = resolveVisitProgress(patient(), [], "u1", { reviewed: true });
    expect(afterReview.current).toBe("vitals");
  });

  it("moves to chart and document after vitals", () => {
    const ready = patient({ simulationPhase: "ready" });
    const progress = resolveVisitProgress(ready, [], "u1", { reviewed: true });
    expect(progress.current).toBe("chart");

    const afterChart = resolveVisitProgress(ready, [], "u1", { reviewed: true, chartChecked: true });
    expect(afterChart.current).toBe("document");
    expect(afterChart.cta?.href).toBe("/simulations/p1/notes/new");
  });

  it("shows instructor wait after submit and closes after cosign", () => {
    const ready = patient({ simulationPhase: "ready" });
    const pending = resolveVisitProgress(ready, [note({ status: "pending_review" })], "u1", {
      reviewed: true,
      chartChecked: true,
    });
    expect(pending.waitingOnInstructor).toBe(true);
    expect(pending.current).toBe("submit");

    const closed = resolveVisitProgress(
      patient({ simulationPhase: "closed" }),
      [note({ status: "cosigned" })],
      "u1",
    );
    expect(closed.closed).toBe(true);
    expect(closed.cta?.href).toContain("clarification");
  });
});

describe("simulationNoteAction", () => {
  it("uses Visit Mode note paths when requested", () => {
    const action = simulationNoteAction(
      patient({ simulationPhase: "ready" }),
      [],
      "u1",
      { visitMode: true },
    );
    expect(action?.href).toBe("/simulations/p1/notes/new");
  });
});
