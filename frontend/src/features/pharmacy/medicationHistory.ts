import type { Medication, Patient, ReconcileStatus, Visit } from "../../types";

export const RECONCILE_OPTIONS: { id: ReconcileStatus; label: string }[] = [
  { id: "taking_as_prescribed", label: "Taking as prescribed" },
  { id: "taking_differently", label: "Taking differently" },
  { id: "not_taking", label: "Not taking" },
  { id: "stopped", label: "Stopped" },
];

/** A medication counts as reconciled for this visit when its history was taken after the visit began. */
export function reconciledThisVisit(med: Medication, visit: Visit | undefined): boolean {
  const start = visit?.checkedInAt ?? visit?.openedAt;
  if (!med.reconciledAt || !start) return false;
  return new Date(med.reconciledAt).getTime() >= new Date(start).getTime() - 1000;
}

export function activeMeds(patient: Patient): Medication[] {
  return patient.medications.filter((m) => (m.status ?? "active") === "active");
}
