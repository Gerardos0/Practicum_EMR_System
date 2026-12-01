import type { MyGrade } from "../../api/notes";

/** Totals for the My grades header. Only co-signed (released) scores count. */
export function gradeSummary(grades: MyGrade[]) {
  const released = grades.filter((g) => g.released && g.total != null && g.maxTotal);
  const earned = released.reduce((sum, g) => sum + (g.total ?? 0), 0);
  const possible = released.reduce((sum, g) => sum + (g.maxTotal ?? 0), 0);
  return {
    graded: released.length,
    percent: possible > 0 ? Math.round((earned / possible) * 100) : null,
    returned: grades.filter((g) => g.note.status === "returned").length,
    inReview: grades.filter((g) => g.note.status === "pending_review").length,
  };
}
