import type { GradeStatus, MyGrade } from "../../api/notes";

/** Totals for the My grades header. Only co-signed (released) scores count toward the grade. */
export function gradeSummary(grades: MyGrade[]) {
  const released = grades.filter((g) => g.released && g.total != null && g.maxTotal);
  const earned = released.reduce((sum, g) => sum + (g.total ?? 0), 0);
  const possible = released.reduce((sum, g) => sum + (g.maxTotal ?? 0), 0);
  return {
    total: grades.length,
    graded: released.length,
    earned,
    possible,
    percent: possible > 0 ? Math.round((earned / possible) * 100) : null,
    returned: grades.filter((g) => g.status === "returned").length,
    inReview: grades.filter((g) => g.status === "pending_review").length,
    toDo: grades.filter((g) => g.status === "returned" || g.status === "draft" || g.status === "not_started").length,
  };
}

/** Student-facing words for each status. The instructor screens say "Needs review"; a student has submitted. */
export const gradeStatusLabel: Record<GradeStatus, string> = {
  not_started: "Not started",
  draft: "In progress",
  signed: "Signed",
  pending_review: "Submitted",
  returned: "Returned to you",
  cosigned: "Graded",
};

export const gradeStatusColor: Record<GradeStatus, "default" | "info" | "warning" | "error" | "success"> = {
  not_started: "default",
  draft: "default",
  signed: "info",
  pending_review: "info",
  returned: "error",
  cosigned: "success",
};

/** One line on what happens next, shown on the assignment page. */
export function nextStep(g: MyGrade): string {
  switch (g.status) {
    case "not_started": return "You haven't started this note. Open the chart to begin.";
    case "draft": return "Your note is still a draft. Finish it and submit it for review.";
    case "signed": return "You signed this note. It is not waiting on a grade.";
    case "pending_review": return "Submitted. Your instructor is reviewing it. Your score shows here once it is co-signed.";
    case "returned": return "Your instructor returned this note. Read the comments below, revise it, and resubmit.";
    case "cosigned": return "Graded and co-signed by your instructor.";
  }
}

export function fmtPoints(value?: number | null) {
  if (value == null) return "–";
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

/** Where the student goes to work on (or reread) the note for this assignment. */
export function notePath(g: MyGrade): string {
  const base = g.mode === "simulation" ? `/simulations/${g.patientId}` : `/patients/${g.patientId}`;
  return g.note ? `${base}/notes/${g.note.id}` : base;
}
