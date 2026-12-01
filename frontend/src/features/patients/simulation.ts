import type { ClinicalNote, Patient, SimulationPhase } from "../../types";

export type VisitStepId = "review" | "vitals" | "chart" | "document" | "submit";

export interface VisitStep {
  id: VisitStepId;
  label: string;
  done: boolean;
  current: boolean;
}

export interface VisitProgress {
  steps: VisitStep[];
  current: VisitStepId;
  cta: { label: string; href?: string; action?: "mark-reviewed" | "mark-vitals" | "mark-chart" } | null;
  waitingOnInstructor: boolean;
  closed: boolean;
}

export function phaseChip(phase?: SimulationPhase | null): { label: string; bgcolor: string; color: string } {
  if (phase === "ready") {
    return { label: "Ready for the visit note", bgcolor: "#E6F4EA", color: "#0D652D" };
  }
  if (phase === "closed") {
    return { label: "Note closed", bgcolor: "#F1F3F4", color: "#3C4043" };
  }
  return { label: "Waiting for vitals", bgcolor: "#FEF7E0", color: "#8A5A00" };
}

/** Classroom chart vs immersive Visit Mode path. */
export function patientChartPath(patient: Pick<Patient, "id" | "mode">): string {
  return patient.mode === "simulation" ? `/simulations/${patient.id}` : `/patients/${patient.id}`;
}

export function simulationNoteAction(
  patient: Patient,
  notes: ClinicalNote[],
  userId: string,
  options?: { visitMode?: boolean },
): { href: string; label: string } | null {
  if (patient.mode !== "simulation") return null;
  const base = options?.visitMode ? `/simulations/${patient.id}` : `/patients/${patient.id}`;
  const phase = patient.simulationPhase ?? "waiting_vitals";
  if (phase === "waiting_vitals") return null;
  if (phase === "ready") {
    if (patient.viewerStation !== "nurse") return null;
    const draft = notes.find((note) => (note.kind ?? "visit") === "visit" && (note.status === "draft" || note.status === "returned"));
    if (draft) return { href: `${base}/notes/${draft.id}`, label: "Continue visit note" };
    if (notes.some((note) => (note.kind ?? "visit") === "visit" && note.status === "pending_review")) return null;
    if (notes.some((note) => (note.kind ?? "visit") === "visit")) return null;
    return { href: `${base}/notes/new`, label: "Start visit note" };
  }
  const open = notes.find((note) => note.kind === "clarification" && note.authorId === userId && (note.status === "draft" || note.status === "returned"));
  if (open) return { href: `${base}/notes/${open.id}`, label: "Continue clarification" };
  return { href: `${base}/notes/new?kind=clarification`, label: "New clarification note" };
}

export function resolveVisitProgress(
  patient: Patient,
  notes: ClinicalNote[],
  userId: string,
  local?: { reviewed?: boolean; vitalsConfirmed?: boolean; chartChecked?: boolean },
): VisitProgress {
  const phase = patient.simulationPhase ?? "waiting_vitals";
  const visitNote = notes.find((note) => (note.kind ?? "visit") === "visit");
  const pending = visitNote?.status === "pending_review";
  const closed = phase === "closed" || visitNote?.status === "cosigned";
  const vitalsUnlocked = phase !== "waiting_vitals";
  // Stay on vitals after the first entry so more vitals/lung sounds can be added.
  const vitalsDone =
    vitalsUnlocked && (Boolean(local?.vitalsConfirmed) || Boolean(visitNote) || pending || closed);
  // Review is informational and shown with vitals; do not block entry.
  const reviewed = true;
  const chartChecked = Boolean(local?.chartChecked) || Boolean(visitNote) || pending || closed;
  const documentDone = Boolean(visitNote) && !["draft", "returned"].includes(visitNote!.status);
  const noteAction = simulationNoteAction(patient, notes, userId, { visitMode: true });

  const defs: { id: VisitStepId; label: string; done: boolean }[] = [
    { id: "review", label: "Review patient", done: reviewed },
    { id: "vitals", label: "Record vitals", done: vitalsDone },
    { id: "chart", label: "Chart review", done: !vitalsDone ? false : chartChecked },
    { id: "document", label: "Document visit", done: documentDone || closed },
    { id: "submit", label: "Submit", done: pending || closed },
  ];

  const current = (defs.find((step) => !step.done)?.id ?? "submit") as VisitStepId;
  const steps: VisitStep[] = defs.map((step) => ({
    ...step,
    current: step.id === current,
  }));

  let cta: VisitProgress["cta"] = null;
  if (closed) {
    cta = noteAction ? { label: noteAction.label, href: noteAction.href } : { label: "Visit closed" };
  } else if (pending) {
    cta = { label: "Waiting for instructor sign-off" };
  } else if (current === "vitals") {
    cta = vitalsUnlocked
      ? { label: "Continue to chart review", action: "mark-vitals" }
      : { label: "Add a vital below to continue" };
  } else if (current === "chart") {
    cta = { label: "Continue to documentation", action: "mark-chart" };
  } else if ((current === "document" || current === "submit") && noteAction) {
    cta = { label: noteAction.label, href: noteAction.href };
  } else if (current === "document" && !noteAction) {
    cta = { label: "Assigned nurse writes the visit note" };
  }

  return {
    steps,
    current,
    cta,
    waitingOnInstructor: pending && !closed,
    closed,
  };
}
