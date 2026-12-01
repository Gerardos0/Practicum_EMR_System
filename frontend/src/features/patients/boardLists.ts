import type { PatientRow } from "../../api/patients";
import { byPatientName, byRoom, isAssignedTo, isCheckedIn, isInRoom, isWaitingRoom } from "./tracker";

/** Which side of the app a list belongs to. Class work and simulation never share a list. */
export type WorkScope = "class" | "simulation";

export type BoardList = "mine" | "all" | "sim-all" | "waiting" | "checked" | "room";

export interface BoardListDef {
  id: BoardList;
  label: string;
  rows: PatientRow[];
  emptyTitle: string;
  emptyBody: string;
}

export function isSimulationRow(row: PatientRow): boolean {
  return row.patient.mode === "simulation";
}

/** Rows that belong in this scope. Case masters never show in either list. */
export function rowsInScope(rows: PatientRow[], scope: WorkScope): PatientRow[] {
  return rows.filter((row) => row.patient.mode !== "case" && isSimulationRow(row) === (scope === "simulation"));
}

/**
 * Tabs for the patient board. Class work gets My list and All. Simulation gets its own
 * clinic tabs (all, waiting room, checked in, in a room), and only simulation patients.
 */
export function boardLists(rows: PatientRow[], scope: WorkScope, isStudent: boolean, userId: string): BoardListDef[] {
  const scoped = rowsInScope(rows, scope);
  if (scope === "simulation") {
    return [
      {
        id: "sim-all",
        label: "All simulations",
        rows: [...scoped].sort(byPatientName),
        emptyTitle: "No simulation patients right now",
        emptyBody: isStudent
          ? "When your instructor starts a simulation and assigns you, it shows up here."
          : "Start a simulation from Cases. Its patients show up here.",
      },
      {
        id: "waiting",
        label: "Waiting room",
        rows: scoped.filter((row) => isWaitingRoom(row.patient)).sort(byPatientName),
        emptyTitle: "The simulation waiting room is empty",
        emptyBody: "Simulation patients show up here until they are checked in.",
      },
      {
        id: "checked",
        label: "Checked in",
        rows: scoped.filter((row) => isCheckedIn(row.patient)).sort(byPatientName),
        emptyTitle: "No simulation patient is checked in",
        emptyBody: "Checking a simulation patient in moves them here. Rooming them moves them to In a room.",
      },
      {
        id: "room",
        label: "In a room",
        rows: scoped.filter((row) => isInRoom(row.patient)).sort(byRoom),
        emptyTitle: "No simulation patient is in a room",
        emptyBody: "Roomed and in-progress simulation visits show up here.",
      },
    ];
  }
  const mine = scoped
    .filter((row) => (isStudent ? isAssignedTo(row.patient, userId) : Boolean(row.patient.ownerId)))
    .sort(byPatientName);
  return [
    {
      id: "mine",
      label: isStudent ? "My list" : "Assigned",
      rows: mine,
      emptyTitle: isStudent ? "No patients are on your list yet" : "No patients are assigned yet",
      emptyBody: isStudent ? "Your instructor will assign charts here." : "Assign a case to put a student copy on this list.",
    },
    {
      id: "all",
      label: "All",
      rows: [...scoped].sort(byPatientName),
      emptyTitle: "No charts in this course yet",
      emptyBody: "Practice and assigned charts show here. Simulation patients are on the Simulation page.",
    },
  ];
}

export function pickList(lists: BoardListDef[], value: string | null): BoardListDef {
  return lists.find((list) => list.id === value) ?? lists[0];
}
