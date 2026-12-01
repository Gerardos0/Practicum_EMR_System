import type { PatientRow } from "../../api/patients";
export const CASELOAD_VIEWS = [
  {
    id: "assigned",
    label: "Assigned patients",
    short: "Assigned",
    emptyTitle: "No assigned patients yet",
    emptyBody: "Your instructor will assign cases here.",
  },
  {
    id: "returned",
    label: "Returned notes",
    short: "Returned",
    emptyTitle: "No returned notes",
    emptyBody: "When an instructor returns a note, that patient shows up here.",
  },
  {
    id: "awaiting",
    // Students read "Needs review" as work for them. These notes are waiting on the instructor.
    label: "Waiting on instructor",
    short: "Waiting",
    emptyTitle: "Nothing waiting on your instructor",
    emptyBody: "Notes you submit for co-signature show up here until your instructor reviews them.",
  },
  {
    id: "flags",
    label: "Items to check",
    short: "Flags",
    emptyTitle: "No dose warnings",
    emptyBody: "Unclear or extreme doses show up here until they are corrected or cleared.",
  },
  {
    id: "practice",
    label: "Practice cases",
    short: "Practice",
    emptyTitle: "No practice cases",
    emptyBody: "Practice patients for this course will show up here.",
  },
] as const;

export type CaseloadView = (typeof CASELOAD_VIEWS)[number]["id"];

export function parseCaseloadView(value: string | null): CaseloadView | undefined {
  return CASELOAD_VIEWS.find((view) => view.id === value)?.id;
}

export function caseloadViewMeta(view: CaseloadView) {
  return CASELOAD_VIEWS.find((item) => item.id === view)!;
}

export function caseloadHref(view: CaseloadView, query = "") {
  const params = new URLSearchParams({ view });
  if (query) params.set("q", query);
  return `/patients?${params.toString()}`;
}

export function matchesCaseload(row: PatientRow, view: CaseloadView, userId?: string): boolean {
  // These are class work views. Simulation patients live on the Simulation page.
  if (row.patient.mode === "case" || row.patient.mode === "simulation") return false;
  switch (view) {
    case "assigned":
      return row.patient.mode === "assessment" && (!userId || row.patient.ownerId === userId);
    case "practice":
      return row.patient.mode === "practice";
    case "returned":
      return row.latestNote?.status === "returned";
    case "awaiting":
      return row.latestNote?.status === "pending_review";
    case "flags":
      return (row.openFlagCount ?? 0) > 0;
  }
}
