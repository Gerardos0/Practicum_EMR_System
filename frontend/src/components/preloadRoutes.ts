import type { Role } from "../types";

// After sign-in, fetch the code for the screens this role opens most, while the
// browser is idle. The first click on each then opens without a loading bar.
const common = [
  () => import("../features/dashboard/DashboardPage"),
  () => import("../features/patients/PatientListPage"),
  () => import("../features/patients/PatientChartPage"),
];

const byRole: Partial<Record<Role, Array<() => Promise<unknown>>>> = {
  student: [
    ...common,
    () => import("../features/encounters/NoteEditorPage"),
    () => import("../features/grades/MyGradesPage"),
    () => import("../features/simulation/SimulationPage"),
  ],
  instructor: [
    ...common,
    () => import("../features/encounters/ReviewQueuePage"),
    () => import("../features/encounters/NoteReviewPage"),
  ],
  course_coordinator: [
    ...common,
    () => import("../features/encounters/ReviewQueuePage"),
    () => import("../features/encounters/NoteReviewPage"),
  ],
};

const done = new Set<string>();

export function preloadRoutes(role: Role) {
  if (done.has(role)) return;
  done.add(role);
  const loaders = byRole[role] ?? [];
  whenIdle(() => loaders.forEach((load) => { load().catch(() => undefined); }));
}

function whenIdle(run: () => void) {
  const idle = (window as Window & { requestIdleCallback?: (cb: () => void) => number }).requestIdleCallback;
  if (idle) idle(run);
  else window.setTimeout(run, 300);
}

/** On the sign-in screen, fetch the next two screens while the person types. */
export function preloadAfterSignIn() {
  if (done.has("sign-in")) return;
  done.add("sign-in");
  whenIdle(() => {
    import("../features/auth/SelectCoursePage").catch(() => undefined);
    import("../features/dashboard/DashboardPage").catch(() => undefined);
  });
}
