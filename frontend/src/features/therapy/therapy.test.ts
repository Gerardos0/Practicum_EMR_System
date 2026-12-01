import { describe, expect, it } from "vitest";
import type { TherapyRecord } from "../../types";
import { eightMinuteUnits, previousValue, thisVisit, treatmentTotals } from "./therapy";

describe("eightMinuteUnits", () => {
  it.each([[0, 0], [7, 0], [8, 1], [22, 1], [23, 2], [37, 2], [38, 3], [52, 3], [53, 4]])("%i timed minutes is %i units", (minutes, units) => {
    expect(eightMinuteUnits(minutes)).toBe(units);
  });
});

const row = (extra: Partial<TherapyRecord>): TherapyRecord => ({ kind: "measure", label: "Knee flexion", details: {}, status: "recorded", ...extra });

describe("flowsheet helpers", () => {
  it("counts only timed minutes toward units", () => {
    const totals = treatmentTotals([
      row({ kind: "treatment", details: { minutes: 15, timed: true } }),
      row({ kind: "treatment", details: { minutes: 10, timed: false } }),
      row({ kind: "treatment", details: { minutes: 9, timed: true } }),
    ]);
    expect(totals).toEqual({ total: 34, timed: 24, units: 2 });
  });

  it("finds the earlier value of the same measure on the same side", () => {
    const a = row({ id: "a", side: "right", value: "0-80" });
    const b = row({ id: "b", side: "left", value: "0-130" });
    const c = row({ id: "c", side: "right", value: "0-95" });
    expect(previousValue([a, b, c], c)?.value).toBe("0-80");
    expect(previousValue([a, b, c], b)).toBeUndefined();
  });

  it("splits this visit's rows from earlier ones", () => {
    const visit = { id: "v2", type: "PT visit", date: "2026-12-01", status: "In progress", careSetting: "Outpatient", chiefComplaint: "", current: true, checkedInAt: "2026-12-01T16:00:00Z" };
    const rows = [row({ id: "old", encounterId: "v1" }), row({ id: "new", encounterId: "v2" })];
    expect(thisVisit(rows, visit).map((r) => r.id)).toEqual(["new"]);
  });
});
