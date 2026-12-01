import type { ClinicalOrderRecord } from "../../api/chart";
import type { ClinicalNote, EncounterStatus, Patient, Visit } from "../../types";
import type { ChartTrack } from "../discipline/track";
import { currentPlan, liveRecords, thisVisit, treatmentTotals } from "../therapy/therapy";

/**
 * The guided visit for class work (practice and assessment charts): one path through the chart in the
 * order the discipline works. Class charts have no check-in, rooming or checkout; those belong to
 * simulation, which has its own page. Steps are derived from the chart itself (vitals, review marks,
 * orders, flowsheet, notes), so the rail and the chart never disagree. Optional steps never block.
 */
export type OfficeStepId =
  | "intake" | "orders" | "results" | "measures" | "goals" | "treatment" | "note" | "sign" | "followup";

export type StepState = "done" | "current" | "todo" | "waiting" | "attention";

export interface OfficeStep {
  id: OfficeStepId;
  label: string;
  state: StepState;
  /** One short line under the label: what's done or what's missing. */
  summary: string;
  optional?: boolean;
}

export interface RoomingChecks {
  vitals: number;
  /** Physical therapy intake asks for a pain rating rather than a full set of vitals. */
  pain: boolean;
  allergiesReviewed: boolean;
  medsReviewed: boolean;
}

export interface OfficeVisit {
  track: ChartTrack;
  visit: Visit | undefined;
  status: EncounterStatus;
  steps: OfficeStep[];
  current: OfficeStepId;
  rooming: RoomingChecks;
  visitNote: ClinicalNote | undefined;
  visitOrders: ClinicalOrderRecord[];
  pendingLabs: ClinicalOrderRecord[];
  /** The visit was closed out (checked out): everything is read-only. */
  finished: boolean;
}

const FLOW: EncounterStatus[] = ["Scheduled", "Checked in", "Roomed", "In progress", "Checked out", "Closed"];

export function atLeast(status: EncounterStatus, target: EncounterStatus): boolean {
  return FLOW.indexOf(status) >= FLOW.indexOf(target);
}

export function currentVisit(patient: Patient): Visit | undefined {
  const visits = patient.visits ?? [];
  return visits.find((row) => row.current)
    ?? [...visits].sort((a, b) => (b.openedAt ?? "").localeCompare(a.openedAt ?? ""))[0];
}

function timeOf(value?: string | null): number {
  return value ? new Date(value).getTime() : NaN;
}

/** When this visit's work began: check-in for simulation, otherwise when the visit was opened (assigned). */
export function visitStart(visit: Visit | undefined): string | null {
  return visit?.checkedInAt ?? visit?.openedAt ?? null;
}

/** Vitals taken during this visit: recorded at or after the visit began. */
export function vitalsThisVisit(patient: Patient, visit: Visit | undefined) {
  const since = timeOf(visitStart(visit));
  if (Number.isNaN(since)) return [];
  return (patient.vitals ?? []).filter(
    (row) => (row.status ?? "recorded") === "recorded" && timeOf(row.recordedAt) >= since - 1000,
  );
}

function noteHasContent(note: ClinicalNote): boolean {
  return Object.values(note.content ?? {}).some((value) => typeof value === "string" && value.trim().length > 0);
}

const INTAKE_LABEL: Record<ChartTrack, string> = {
  general: "Intake",
  pharmacy: "Medication history",
  physical_therapy: "Intake",
};

const INTAKE_TODO: Record<ChartTrack, string> = {
  general: "Vitals, allergies, medications",
  pharmacy: "Vitals, allergies, what they actually take",
  physical_therapy: "Pain rating, allergies, medications",
};

const INTAKE_DONE: Record<ChartTrack, (r: RoomingChecks) => string> = {
  general: (r) => `${r.vitals} vital${r.vitals === 1 ? "" : "s"} · allergies and meds reviewed`,
  pharmacy: (r) => `${r.vitals} vital${r.vitals === 1 ? "" : "s"} · medication history complete`,
  physical_therapy: () => "Pain rated · allergies and meds reviewed",
};

export function intakeLabel(track: ChartTrack): string {
  return INTAKE_LABEL[track];
}

/** What intake still needs, as nouns for the rail ("vitals") or as instructions ("record ..."). */
export function roomingGaps(track: ChartTrack, r: RoomingChecks, form: "noun" | "verb"): string[] {
  const noun = form === "noun";
  const gaps = track === "physical_therapy"
    ? [!r.pain && (noun ? "pain rating" : "record a pain rating")]
    : [r.vitals === 0 && (noun ? "vitals" : "record at least one vital")];
  gaps.push(!r.allergiesReviewed && (noun ? "allergy review" : "review allergies"));
  gaps.push(!r.medsReviewed && (noun
    ? track === "pharmacy" ? "medication history" : "medication review"
    : track === "pharmacy" ? "complete the medication history" : "review medications"));
  return gaps.filter(Boolean) as string[];
}

export function resolveOfficeVisit(
  patient: Patient,
  notes: ClinicalNote[],
  orders: ClinicalOrderRecord[],
  options: { ordersEnabled: boolean; track?: ChartTrack; instructorName?: (id?: string) => string | undefined },
): OfficeVisit {
  // Pharmacy runs a medication history and orders labs; physical therapy measures, sets goals, and treats.
  const track: ChartTrack = options.track ?? "general";
  const ordersEnabled = track === "pharmacy" || (track === "general" && options.ordersEnabled);
  const visit = currentVisit(patient);
  const status = (visit?.status as EncounterStatus | undefined) ?? patient.status.encounter;
  const finished = atLeast(status, "Checked out");

  const visitVitals = vitalsThisVisit(patient, visit);
  const therapy = thisVisit(liveRecords(patient), visit);
  const rooming: RoomingChecks = {
    vitals: visitVitals.length,
    pain: visitVitals.some((row) => /pain/i.test(row.label)) || therapy.some((row) => row.kind === "measure" && row.category === "pain"),
    allergiesReviewed: Boolean(visit?.allergiesReviewedAt),
    medsReviewed: Boolean(visit?.medsReviewedAt),
  };
  const intakeGaps = roomingGaps(track, rooming, "noun");

  const visitNotes = notes
    .filter((note) => (note.kind ?? "visit") === "visit" && (!visit || note.encounterId === visit.id))
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  const visitNote = visitNotes[0];
  const visitOrders = orders.filter(
    (row) => row.status !== "cancelled" && (!visit || !row.encounterId || row.encounterId === visit.id),
  );
  const labOrders = visitOrders.filter((row) => row.kind === "lab");
  const pendingLabs = labOrders.filter((row) => row.status === "ordered");

  const submitted = visitNote && ["pending_review", "cosigned", "signed"].includes(visitNote.status);
  const returned = visitNote?.status === "returned";
  const assessment = patient.mode === "assessment";
  const reviewer = options.instructorName?.(visitNote?.routedToId);

  const measures = therapy.filter((row) => row.kind === "measure");
  const goals = liveRecords(patient).filter((row) => row.kind === "goal" && row.details.progress !== "discontinued");
  const plan = currentPlan(patient);
  const totals = treatmentTotals(therapy);

  type Def = Omit<OfficeStep, "state"> & { done: boolean; waiting?: boolean; attention?: boolean };
  const defs: Def[] = [
    {
      id: "intake",
      label: INTAKE_LABEL[track],
      done: intakeGaps.length === 0,
      summary: intakeGaps.length === 0
        ? INTAKE_DONE[track](rooming)
        : intakeGaps.length === 3
          ? INTAKE_TODO[track]
          : `Still needs ${intakeGaps.join(", ")}`,
    },
    ...(ordersEnabled
      ? [
        {
          id: "orders" as const,
          label: "Orders",
          optional: true,
          done: visitOrders.length > 0,
          summary: visitOrders.length
            ? `${visitOrders.length} order${visitOrders.length === 1 ? "" : "s"} placed`
            : "Optional · none placed",
        },
        {
          id: "results" as const,
          label: track === "pharmacy" ? "Monitoring" : "Results",
          optional: true,
          done: labOrders.length > 0 && pendingLabs.length === 0,
          waiting: pendingLabs.length > 0,
          summary: labOrders.length === 0
            ? "Optional · no labs ordered"
            : pendingLabs.length
              ? `${pendingLabs.length} pending`
              : "All resulted",
        },
      ]
      : []),
    ...(track === "physical_therapy"
      ? [
        {
          id: "measures" as const,
          label: "Tests & measures",
          done: measures.length > 0,
          summary: measures.length ? `${measures.length} recorded this visit` : "ROM, strength, special tests, outcome scores",
        },
        {
          id: "goals" as const,
          label: "Goals & plan of care",
          done: goals.length > 0 && Boolean(plan),
          summary: [
            goals.length ? `${goals.length} goal${goals.length === 1 ? "" : "s"}` : "No goals",
            plan ? `plan ${plan.details.frequency ?? ""}`.trim() : "no plan of care",
          ].join(" · "),
        },
        {
          id: "treatment" as const,
          label: "Treatment",
          optional: true,
          done: totals.total > 0,
          summary: totals.total ? `${totals.total} min · ${totals.units} timed unit${totals.units === 1 ? "" : "s"}` : "Optional · none recorded",
        },
      ]
      : []),
    {
      id: "note",
      label: "Note",
      done: Boolean(visitNote && (submitted || (!returned && noteHasContent(visitNote)))),
      attention: returned,
      summary: !visitNote
        ? "Not started"
        : returned
          ? "Returned · revise and resubmit"
          : submitted
            ? "Signed"
            : noteHasContent(visitNote)
              ? "Draft saved"
              : "Started · nothing written yet",
    },
    {
      id: "sign",
      label: assessment ? "Sign & route" : "Sign",
      done: Boolean(submitted),
      waiting: visitNote?.status === "pending_review",
      attention: returned,
      summary: !visitNote || visitNote.status === "draft"
        ? assessment ? "Choose a reviewer and submit" : "Sign the note"
        : returned
          ? "Sent back by your instructor"
          : visitNote.status === "pending_review"
            ? `Waiting on ${reviewer ?? "your instructor"}`
            : visitNote.status === "cosigned"
              ? `Co-signed${visitNote.cosignedByName ? ` by ${visitNote.cosignedByName}` : ""}`
              : "Signed",
    },
    {
      id: "followup",
      label: "Follow-up",
      optional: true,
      done: false,
      summary: "Optional · appointment or referral",
    },
  ];

  // The current step is the first required step that isn't done. Optional steps never hold the visit.
  const firstOpen = defs.find((step) => !step.done && !step.optional);
  const current = (firstOpen ?? defs[defs.length - 1]).id as OfficeStepId;

  const steps: OfficeStep[] = defs.map(({ done, waiting, attention, ...step }) => ({
    ...step,
    state: done
      ? "done"
      : attention
        ? "attention"
        : step.id === current
          ? waiting ? "waiting" : "current"
          : waiting ? "waiting" : "todo",
  }));

  return { track, visit, status, steps, current, rooming, visitNote, visitOrders, pendingLabs, finished };
}

/** What the sticky Continue button does on a step: open the note, or move to the next step. */
export type PrimaryAction =
  | { kind: "note"; label: string }
  | { kind: "goto"; step: OfficeStepId; label: string; hint?: string }
  | { kind: "none"; label: string };

export function primaryAction(view: OfficeVisit, step: OfficeStepId, canAct: boolean): PrimaryAction {
  const ids = view.steps.map((row) => row.id);
  const after = ids[ids.indexOf(step) + 1] as OfficeStepId | undefined;
  const label = (id: OfficeStepId) => view.steps.find((row) => row.id === id)?.label ?? "";
  const next = (hint?: string): PrimaryAction => (after
    ? { kind: "goto", step: after, label: `Continue: ${label(after)}`, hint }
    : { kind: "none", label: view.visitNote?.status === "pending_review" ? "Waiting on your instructor" : "Visit complete" });

  if (view.finished || !canAct) return next();
  if (step === "intake") {
    const missing = roomingGaps(view.track, view.rooming, "verb");
    return next(missing.length ? `Still to do: ${missing.join(", ")}.` : undefined);
  }
  if (step === "note" && (!view.visitNote || view.visitNote.status === "draft" || view.visitNote.status === "returned")) {
    return { kind: "note", label: !view.visitNote ? "Start note" : view.visitNote.status === "returned" ? "Revise returned note" : "Continue note" };
  }
  if (step === "sign" && (!view.visitNote || ["draft", "returned"].includes(view.visitNote.status))) {
    return { kind: "note", label: "Open note to sign" };
  }
  return next();
}
