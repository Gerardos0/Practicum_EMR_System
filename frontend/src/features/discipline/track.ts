import { listCoursesForUser, peekCourses } from "../../api/courses";
import type { Course } from "../../types";
import { useAsync } from "../../utils/useAsync";
import { useSession } from "../auth/useSession";

/**
 * Which clinical workflow a course's charts use. Each track gets its own visit steps and chart panels:
 * pharmacy (medication history, orders, monitoring) and physical therapy (tests and measures, goals and
 * plan of care, treatment). Other courses use the general office visit.
 */
export type ChartTrack = "pharmacy" | "physical_therapy" | "general";

export function trackForCourse(course: Pick<Course, "code" | "track"> | undefined, fallbackDiscipline?: string): ChartTrack {
  if (course?.track === "pharmacy" || course?.track === "physical_therapy") return course.track;
  if (course?.track === "nursing") return "general";
  const code = course?.code?.trim().toUpperCase() ?? "";
  if (code.startsWith("PHAR")) return "pharmacy";
  if (code.startsWith("PHYT")) return "physical_therapy";
  if (!course && fallbackDiscipline === "pharmacy") return "pharmacy";
  if (!course && fallbackDiscipline === "physical_therapy") return "physical_therapy";
  return "general";
}

export function useChartTrack(): ChartTrack {
  const { user, courseId, discipline } = useSession();
  const courses = useAsync(() => listCoursesForUser(), [user.id]);
  // The cached list answers on first render, so labels and layouts do not flip once it loads.
  const course = (courses.data ?? peekCourses())?.find((item) => item.id === courseId);
  return trackForCourse(course, discipline);
}
