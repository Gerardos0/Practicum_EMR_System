import { describe, expect, it } from "vitest";
import type { PatientRow } from "../../api/patients";
import { boardLists, pickList, rowsInScope } from "./boardLists";
import { matchesCaseload } from "./caseload";

function row(id: string, mode: string, encounter = "In progress", ownerId: string | null = "u1"): PatientRow {
  return {
    patient: {
      id, mode, ownerId, lastName: id, firstName: "Test", status: { encounter }, labs: [],
    },
    latestNote: { status: "returned", updatedAt: "2026-12-01T00:00:00Z" },
  } as unknown as PatientRow;
}

const rows = [
  row("hw", "assessment", "Office visit"),
  row("practice", "practice", "In progress", null),
  row("simWait", "simulation", "Scheduled", null),
  row("simIn", "simulation", "Checked in", null),
  row("simRoom", "simulation", "Roomed", null),
  row("master", "case"),
];

const ids = (list: PatientRow[]) => list.map((r) => r.patient.id).sort();

describe("class and simulation lists", () => {
  it("keeps simulation patients out of class lists", () => {
    const lists = boardLists(rows, "class", true, "u1");
    expect(lists.map((l) => l.id)).toEqual(["mine", "all"]);
    for (const list of lists) expect(list.rows.every((r) => r.patient.mode !== "simulation")).toBe(true);
    expect(ids(lists[1].rows)).toEqual(["hw", "practice"]);
  });

  it("puts only simulation patients in the simulation tabs", () => {
    const lists = boardLists(rows, "simulation", true, "u1");
    expect(lists.map((l) => l.label)).toEqual(["All simulations", "Waiting room", "Checked in", "In a room"]);
    expect(ids(lists[0].rows)).toEqual(["simIn", "simRoom", "simWait"]);
    expect(ids(pickList(lists, "checked").rows)).toEqual(["simIn"]);
    expect(ids(pickList(lists, "room").rows)).toEqual(["simRoom"]);
    // A class tab id falls back to the first simulation tab.
    expect(pickList(lists, "mine").id).toBe("sim-all");
  });

  it("never shows case masters", () => {
    expect(ids(rowsInScope(rows, "class"))).toEqual(["hw", "practice"]);
  });

  it("leaves simulation notes out of the class caseload counts", () => {
    expect(rows.filter((r) => matchesCaseload(r, "returned")).map((r) => r.patient.id)).toEqual(["hw", "practice"]);
  });
});
