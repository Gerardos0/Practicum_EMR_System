import { describe, expect, it } from "vitest";
import type { GradeStatus, MyGrade } from "../../api/notes";
import { gradeSummary, notePath } from "./summary";

const grade = (status: GradeStatus, released: boolean, total?: number, maxTotal?: number) =>
  ({ status, released, total, maxTotal, criteria: [], patientId: "p1", mode: "assessment" }) as unknown as MyGrade;

describe("gradeSummary", () => {
  it("counts only released scores toward the course grade", () => {
    const s = gradeSummary([
      grade("cosigned", true, 8, 10),
      grade("cosigned", true, 4, 10),
      grade("pending_review", false),
      grade("returned", false),
      grade("not_started", false),
    ]);
    expect(s).toMatchObject({ total: 5, graded: 2, earned: 12, possible: 20, percent: 60, returned: 1, inReview: 1, toDo: 2 });
  });

  it("has no percent before anything is graded", () => {
    expect(gradeSummary([grade("pending_review", false)]).percent).toBeNull();
  });
});

describe("notePath", () => {
  it("opens the chart when the note is not started, and the note otherwise", () => {
    expect(notePath(grade("not_started", false))).toBe("/patients/p1");
    expect(notePath({ ...grade("draft", false), note: { id: "n1" } } as unknown as MyGrade)).toBe("/patients/p1/notes/n1");
    expect(notePath({ ...grade("draft", false), mode: "simulation", note: { id: "n1" } } as unknown as MyGrade)).toBe("/simulations/p1/notes/n1");
  });
});
