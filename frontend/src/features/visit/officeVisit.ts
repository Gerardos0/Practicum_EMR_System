import type { ClinicalOrderRecord } from "../../api/chart";
import type { ClinicalNote, EncounterStatus, Patient, Visit } from "../../types";
import type { ChartTrack } from "../discipline/track";
import { currentPlan, liveRecords, thisVisit, treatmentTotals } from "../therapy/therapy";

/**
 * The guided office visit: one path through the chart, in the order a clinic runs it.
 * Steps are derived from the chart itself (visit status, vitals, review marks, orders, notes), so the rail
 * and the chart never disagree. Orders and results are optional, as in a real clinic, and never block.
 */
export type OfficeStepId =
  | "checkin" | "rooming" | "orders" | "results" | "measures" | "goals" | "treatment" | "note" | "sign" | "checkout";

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
  /** Why checkout can't happen yet, or null when it can. */
  checkoutBlocker: string | null;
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

/** Vitals taken during this visit: recorded at or after check-in. */
export function vitalsThisVisit(patient: Patient, visit: Visit | undefined) {
  const since = timeOf(visit?.checkedInAt);
  if (Number.isNaN(since)) return [];
  return (patient.vitals ?? []).filter(
    (row) => (row.status ?? "recorded") === "recorded" && timeOf(row.recordedAt) >= since - 1000,
  );
}

function noteHasContent(note: ClinicalNote): boolean {
  return Object.values(note.content ?? {}).some((value) => typeof value === "string" && value.trim().length > 0);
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
  const checkedIn = atLeast(status, "Checked in");
  const roomed = atLeast(status, "Roomed");

  const visitVitals = vitalsThisVisit(patient, visit);
  const therapy = thisVisit(liveRecords(patient), visit);
  const rooming: RoomingChecks = {
    vitals: visitVitals.length,
    pain: visitVitals.some((row) => /pain/i.test(row.label)) || therapy.some((row) => row.kind === "measure" && row.category === "pain"),
    allergiesReviewed: Boolean(visit?.allergiesReviewedAt),
    medsReviewed: Boolean(visit?.medsReviewedAt),
  };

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

  let checkoutBlocker: string | null = null;
  if (!finished) {
    if (!atLeast(status, "In progress")) checkoutBlocker = "Start the visit before checking the patient out.";
    else if (visitNote?.status === "draft" || returned) checkoutBlocker = "Sign the visit note before checkout.";
    else if (assessment && visitNote?.status !== "cosigned") {
      checkoutBlocker = "Checkout waits until your instructor co-signs the note.";
    }
  }

  const missingRooming = roomingGaps(track, rooming, "noun");
  const roomingLabel = ROOMING_LABEL[track];

  const measures = therapy.filter((row) => row.kind === "measure");
  const goals = liveRecords(patient).filter((row) => row.kind === "goal" && row.details.progress !== "discontinued");
  const plan = currentPlan(patient);
  const totals = treatmentTotals(therapy);

  const reviewer = options.instructorName?.(visitNote?.routedToId);

  type Def = Omit<OfficeStep, "state"> & { done: boolean; waiting?: boolean; attention?: boolean };
  const defs: Def[] = [
    {
      id: "checkin",
      label: "Check in",
      done: checkedIn,
      summary: checkedIn
        ? `Checked in${visit?.checkedInByName ? ` by ${visit.checkedInByName}` : ""}`
        : "Not checked in yet",
    },
    {
      id: "rooming",
      label: roomingLabel,
      done: roomed,
      summary: roomed
        ? ROOMING_DONE[track](rooming)
        : !checkedIn
          ? ROOMING_TODO[track]
          : missingRooming.length
            ? `Still needs ${missingRooming.join(", ")}`
            : `Ready to finish ${roomingLabel.toLowerCase()}`,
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
      id: "checkout",
      label: "Checkout",
      done: finished,
      waiting: !finished && Boolean(submitted) && Boolean(checkoutBlocker),
      summary: finished ? `Visit ${status.toLowerCase()}` : "Follow-up, referral, check out",
    },
  ];

  // The current step is the first required step that isn't done. Optional steps never hold the visit.
  const firstOpen = defs.find((step) => !step.done && !step.optional) ?? defs[defs.length - 1];
  const current = firstOpen.id as OfficeStepId;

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

  return { track, visit, status, steps, current, rooming, visitNote, visitOrders, pendingLabs, checkoutBlocker, finished };
}

const ROOMING_LABEL: Record<ChartTrack, string> = {
  general: "Rooming",
  pharmacy: "Medication history",
  physical_therapy: "Intake",
};

const ROOMING_TODO: Record<ChartTrack, string> = {
  general: "Vitals, allergies, medications",
  pharmacy: "Vitals, allergies, what they actually take",
  physical_therapy: "Pain rating, allergies, medications",
};

const ROOMING_DONE: Record<ChartTrack, (r: RoomingChecks) => string> = {
  general: (r) => `${r.vitals || "No"} vital${r.vitals === 1 ? "" : "s"} · allergies and meds reviewed`,
  pharmacy: (r) => `${r.vitals || "No"} vital${r.vitals === 1 ? "" : "s"} · medication history complete`,
  physical_therapy: () => "Pain rated · allergies and meds reviewed",
};

/** What rooming still needs, as nouns for the rail ("vitals") or as instructions for the button ("record ..."). */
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

/** What the sticky Continue button does on a step: an action on the visit, or a move to the next step. */
export type PrimaryAction =
  | { kind: "advance"; to: EncounterStatus; label: string; disabledReason?: string }
  | { kind: "note"; label: string }
  | { kind: "goto"; step: OfficeStepId; label: string }
  | { kind: "none"; label: string };

export function primaryAction(view: OfficeVisit, step: OfficeStepId, canAct: boolean): PrimaryAction {
  const ids = view.steps.map((row) => row.id);
  const after = ids[ids.indexOf(step) + 1] as OfficeStepId | undefined;
  const label = (id: OfficeStepId) => view.steps.find((row) => row.id === id)?.label ?? "";
  const next = (): PrimaryAction => (after ? { kind: "goto", step: after, label: `Continue: ${label(after)}` } : { kind: "none", label: "Visit complete" });

  if (view.finished) return next();
  if (step === "checkin" && view.status === "Scheduled") {
    return canAct ? { kind: "advance", to: "Checked in", label: "Check in" } : { kind: "none", label: "Not checked in" };
  }
  if (step === "rooming" && view.status === "Checked in") {
    const missing = roomingGaps(view.track, view.rooming, "verb");
    const name = ROOMING_LABEL[view.track].toLowerCase();
    return canAct
      ? { kind: "advance", to: "Roomed", label: `Finish ${name}`, disabledReason: missing.length ? `First ${missing.join(", ")}.` : undefined }
      : { kind: "none", label: `${ROOMING_LABEL[view.track]} in progress` };
  }
  // The clinician's part of the visit starts from any step after rooming.
  const providerSteps: OfficeStepId[] = ["orders", "results", "measures", "goals", "treatment", "note"];
  if (providerSteps.includes(step) && view.status === "Roomed") {
    return canAct ? { kind: "advance", to: "In progress", label: "Start visit" } : next();
  }
  if (step === "note" && canAct && (!view.visitNote || view.visitNote.status === "draft" || view.visitNote.status === "returned")) {
    return { kind: "note", label: !view.visitNote ? "Start note" : view.visitNote.status === "returned" ? "Revise returned note" : "Continue note" };
  }
  if (step === "sign" && canAct && (!view.visitNote || ["draft", "returned"].includes(view.visitNote.status))) {
    return { kind: "note", label: "Open note to sign" };
  }
  if (step === "checkout") {
    return canAct
      ? { kind: "advance", to: "Checked out", label: "Check out", disabledReason: view.checkoutBlocker ?? undefined }
      : { kind: "none", label: view.checkoutBlocker ?? "Ready for checkout" };
  }
  return next();
}
