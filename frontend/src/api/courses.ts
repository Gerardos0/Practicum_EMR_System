import type { ActivityRow, AtRiskReport, Course, CourseStatus, User } from "../types";
import { ApiError, downloadFile, readSession, request } from "./client";

// The course list barely changes during a session but is read by the header, the
// side nav and several pages. Keep it for a minute per user, and drop it whenever
// a course is changed from this browser.
const COURSE_TTL_MS = 60_000;
type CourseCache = { userId: string; at: number; courses: Promise<Course[]>; value?: Course[] };
let courseCache: CourseCache | null = null;

function currentUserId(): string {
  return readSession()?.user.id ?? "";
}

export function clearCourseCache() {
  courseCache = null;
}

/** The cached course list for the signed-in user, if one is already loaded. */
export function peekCourses(): Course[] | undefined {
  const userId = currentUserId();
  return courseCache && courseCache.userId === userId ? courseCache.value : undefined;
}

export function listCoursesForUser(): Promise<Course[]> {
  const userId = currentUserId();
  if (courseCache && courseCache.userId === userId && Date.now() - courseCache.at < COURSE_TTL_MS) {
    return courseCache.courses;
  }
  const entry: CourseCache = { userId, at: Date.now(), courses: request<Course[]>("/courses") };
  entry.courses.then(
    (value) => { entry.value = value; },
    () => { if (courseCache === entry) courseCache = null; },
  );
  courseCache = entry;
  return entry.courses;
}

export async function getCourse(id: string): Promise<Course | undefined> {
  const known = peekCourses()?.find((course) => course.id === id);
  if (known) return known;
  try {
    return await request<Course>(`/courses/${id}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return undefined;
    throw error;
  }
}

function fresh<T>(call: Promise<T>): Promise<T> {
  clearCourseCache();
  return call.finally(clearCourseCache);
}

export async function listInstructors(courseId: string): Promise<User[]> {
  return request<User[]>(`/courses/${courseId}/instructors`);
}

export async function createCourse(input: Pick<Course, "code" | "title" | "term">): Promise<Course> {
  return fresh(request<Course>("/courses", { method: "POST", query: { role: "admin" }, json: input }));
}

export async function setCoursePolicy(
  courseId: string,
  body: Pick<Course, "guardrailProfile" | "guardrailMode" | "aiAssist">,
): Promise<Course> {
  return fresh(request<Course>(`/courses/${courseId}/policy`, { method: "PATCH", query: { role: "admin" }, json: body }));
}

export async function setCourseStatus(courseId: string, status: CourseStatus): Promise<Course> {
  return fresh(request<Course>(`/courses/${courseId}/status`, { method: "POST", query: { role: "admin" }, json: { status } }));
}

export async function uploadGradingGuide(courseId: string, file: File): Promise<Course> {
  const formData = new FormData();
  formData.append("file", file);
  return fresh(request<Course>(`/courses/${courseId}/grading-guide`, { method: "POST", formData }));
}

export async function saveGradingGuide(
  courseId: string,
  criteria: { id?: string; label: string; detail: string; max_points: number | null }[],
): Promise<Course> {
  return request<Course>(`/courses/${courseId}/grading-guide`, { method: "PUT", json: { criteria } });
}

export function downloadGrades(courseId: string, role: string, caseKey: string): Promise<void> {
  return downloadFile(`/reports/courses/${courseId}/grades.xlsx`, "case-grades.xlsx", { role, case_key: caseKey });
}

export function getActivity(courseId: string, role: string, start: string, end: string): Promise<{ rows: ActivityRow[] }> {
  return request(`/reports/courses/${courseId}/activity`, { query: { role, start, end } });
}

export function getAtRisk(courseId: string, role: string): Promise<AtRiskReport> {
  return request(`/reports/courses/${courseId}/at-risk`, { query: { role } });
}

export function setInactivityDays(courseId: string, days: number): Promise<Course> {
  return fresh(request(`/courses/${courseId}/inactivity-days`, { method: "PATCH", json: { days } }));
}

export function downloadChartTime(courseId: string, role: string, start: string, end: string): Promise<void> {
  return downloadFile(`/reports/courses/${courseId}/activity.xlsx`, "student-activity.xlsx", { role, start, end });
}

export function downloadAllActivity(start: string, end: string): Promise<void> {
  return downloadFile("/reports/activity.xlsx", "student-activity.xlsx", { start, end });
}
