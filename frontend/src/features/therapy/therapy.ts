import type { GoalProgress, Patient, TherapyRecord, Visit } from "../../types";

/** Kinds of tests and measures a PT records, with common items so students pick standard names. */
export const MEASURE_CATEGORIES: { id: string; label: string; unit?: string; hint: string; presets: string[] }[] = [
  {
    id: "pain", label: "Pain", unit: "/10", hint: "0 to 10 numeric rating",
    presets: ["Pain at rest (NPRS)", "Pain with activity (NPRS)", "Worst pain, past 24 h (NPRS)"],
  },
  {
    id: "rom", label: "Range of motion", unit: "deg", hint: "Goniometry, e.g. 0-95",
    presets: [
      "Knee flexion (AROM)", "Knee extension (AROM)", "Hip flexion (AROM)", "Hip abduction (AROM)",
      "Shoulder flexion (AROM)", "Shoulder abduction (AROM)", "Shoulder external rotation (AROM)",
      "Ankle dorsiflexion (AROM)", "Lumbar flexion (AROM)", "Lumbar extension (AROM)", "Cervical rotation (AROM)",
    ],
  },
  {
    id: "mmt", label: "Strength (MMT)", hint: "Manual muscle test grade, e.g. 4-/5",
    presets: [
      "Quadriceps", "Hamstrings", "Gluteus medius", "Gluteus maximus", "Hip flexors", "Ankle dorsiflexors",
      "Shoulder flexors", "Rotator cuff (ER)", "Grip (dynamometer)",
    ],
  },
  {
    id: "special_test", label: "Special test", hint: "Positive or negative, with what reproduced symptoms",
    presets: [
      "Straight leg raise", "Slump test", "FABER", "Lachman", "Anterior drawer", "McMurray",
      "Neer impingement", "Hawkins-Kennedy", "Thomas test",
    ],
  },
  {
    id: "outcome", label: "Outcome measure", hint: "Standardized score",
    presets: [
      "Oswestry Disability Index (ODI)", "Lower Extremity Functional Scale (LEFS)", "QuickDASH",
      "Neck Disability Index (NDI)", "Patient-Specific Functional Scale (PSFS)",
    ],
  },
  {
    id: "balance", label: "Balance", hint: "Score or time",
    presets: ["Berg Balance Scale", "Single-leg stance", "Romberg"],
  },
  {
    id: "gait", label: "Gait and mobility", hint: "Time, speed, or distance",
    presets: ["Timed Up and Go (TUG)", "10-meter walk test", "6-minute walk test", "Five times sit to stand"],
  },
  { id: "other", label: "Other", hint: "Anything else you measured", presets: [] },
];

export const OUTCOME_UNITS: Record<string, string> = {
  "Oswestry Disability Index (ODI)": "%",
  "Lower Extremity Functional Scale (LEFS)": "/80",
  QuickDASH: "/100",
  "Neck Disability Index (NDI)": "/50",
  "Patient-Specific Functional Scale (PSFS)": "/10",
  "Berg Balance Scale": "/56",
  "Timed Up and Go (TUG)": "s",
  "Single-leg stance": "s",
  "Five times sit to stand": "s",
  "10-meter walk test": "m/s",
  "6-minute walk test": "m",
};

export const TREATMENT_CATEGORIES: { id: string; label: string }[] = [
  { id: "therapeutic_exercise", label: "Therapeutic exercise" },
  { id: "neuromuscular_reeducation", label: "Neuromuscular re-education" },
  { id: "manual_therapy", label: "Manual therapy" },
  { id: "gait_training", label: "Gait training" },
  { id: "therapeutic_activity", label: "Therapeutic activity" },
  { id: "modality", label: "Modality" },
  { id: "education", label: "Patient education / home program" },
  { id: "other", label: "Other" },
];

export const GOAL_PROGRESS: { id: GoalProgress; label: string }[] = [
  { id: "not_started", label: "Not started" },
  { id: "progressing", label: "Progressing" },
  { id: "met", label: "Met" },
  { id: "not_met", label: "Not met" },
  { id: "discontinued", label: "Discontinued" },
];

export const PROGNOSIS = ["Excellent", "Good", "Fair", "Poor"];

export function categoryLabel(id?: string | null): string {
  return MEASURE_CATEGORIES.find((c) => c.id === id)?.label
    ?? TREATMENT_CATEGORIES.find((c) => c.id === id)?.label
    ?? (id ?? "");
}

export function sideLabel(side?: string | null): string {
  return side === "left" ? "L" : side === "right" ? "R" : side === "bilateral" ? "B" : "";
}

export function liveRecords(patient: Patient): TherapyRecord[] {
  return (patient.therapyRecords ?? []).filter((row) => (row.status ?? "recorded") === "recorded");
}

/** Rows recorded during this visit (by encounter when known, otherwise since the visit began). */
export function thisVisit(rows: TherapyRecord[], visit: Visit | undefined): TherapyRecord[] {
  if (!visit) return [];
  const start = visit.checkedInAt ?? visit.openedAt;
  const since = start ? new Date(start).getTime() : NaN;
  return rows.filter((row) => row.encounterId
    ? row.encounterId === visit.id
    : !Number.isNaN(since) && row.recordedAt != null && new Date(row.recordedAt).getTime() >= since);
}

export function currentPlan(patient: Patient): TherapyRecord | undefined {
  return [...liveRecords(patient)].reverse().find((row) => row.kind === "plan");
}

export function activeGoals(patient: Patient): TherapyRecord[] {
  return liveRecords(patient).filter((row) => row.kind === "goal" && !["met", "discontinued"].includes(row.details.progress ?? ""));
}

/**
 * Units for timed treatment under the CMS 8-minute rule: total timed minutes, 15 per unit, with a unit
 * counted once 8 or more minutes remain. Teaching value only; no amounts are shown anywhere.
 */
export function eightMinuteUnits(totalTimedMinutes: number): number {
  if (totalTimedMinutes < 8) return 0;
  return Math.floor(totalTimedMinutes / 15) + (totalTimedMinutes % 15 >= 8 ? 1 : 0);
}

export function treatmentTotals(rows: TherapyRecord[]) {
  const treatments = rows.filter((row) => row.kind === "treatment");
  const total = treatments.reduce((sum, row) => sum + (row.details.minutes ?? 0), 0);
  const timed = treatments.filter((row) => row.details.timed !== false).reduce((sum, row) => sum + (row.details.minutes ?? 0), 0);
  return { total, timed, units: eightMinuteUnits(timed) };
}

/** Earlier value of the same measure (same item and side), for showing change since last time. */
export function previousValue(rows: TherapyRecord[], row: TherapyRecord): TherapyRecord | undefined {
  const same = rows.filter((other) => other.kind === "measure" && other.label === row.label && (other.side ?? "") === (row.side ?? ""));
  const index = same.findIndex((other) => other.id === row.id);
  return index > 0 ? same[index - 1] : undefined;
}
