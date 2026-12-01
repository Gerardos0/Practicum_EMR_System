import { describe, expect, it } from "vitest";
import type { MyGrade } from "../../api/notes";
import { gradeSummary } from "./summary";

const grade = (status: string, released: boolean, total?: number, maxTotal?: number) =>
  ({ note: { status }, released, total, maxTotal, criteria: [] }) as unknown as MyGrade;

describe("gradeSummary", () => {
  it("counts only released scores toward the overall percent", () => {
    const s = gradeSummary([
      grade("cosigned", true, 8, 10),
      grade("cosigned", true, 4, 10),
      grade("pending_review", false),
      grade("returned", false),
    ]);
    expect(s).toEqual({ graded: 2, percent: 60, returned: 1, inReview: 1 });
  });

  it("has no percent before anything is graded", () => {
    expect(gradeSummary([grade("pending_review", false)]).percent).toBeNull();
  });
});
