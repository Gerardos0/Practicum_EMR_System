import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { DisplayPrefsProvider } from "./theme/DisplayPrefsProvider";
import { AuthProvider } from "./features/auth/AuthContext";
import { useAuth } from "./features/auth/useSession";
import RequireAuth from "./features/auth/RequireAuth";
import LoginPage from "./features/auth/LoginPage";
import AppShell from "./components/AppShell";
import { homePathFor } from "./utils/permissions";
import RouteFallback from "./components/RouteFallback";
import { preloadAfterSignIn } from "./components/preloadRoutes";

// Each screen loads on first visit, so sign-in does not wait for the whole app.
const ChangePasswordPage = lazy(() => import("./features/auth/ChangePasswordPage"));
const SelectCoursePage = lazy(() => import("./features/auth/SelectCoursePage"));
const PatientListPage = lazy(() => import("./features/patients/PatientListPage"));
const PatientChartPage = lazy(() => import("./features/patients/PatientChartPage"));
const PatientPortalPage = lazy(() => import("./features/portal/PatientPortalPage"));
const NoteEditorPage = lazy(() => import("./features/encounters/NoteEditorPage"));
const ReviewQueuePage = lazy(() => import("./features/encounters/ReviewQueuePage"));
const NoteReviewPage = lazy(() => import("./features/encounters/NoteReviewPage"));
const CaseListPage = lazy(() => import("./features/cases/CaseListPage"));
const CaseEditorPage = lazy(() => import("./features/cases/CaseEditorPage"));
const RosterImportPage = lazy(() => import("./features/admin/RosterImportPage"));
const AuditLogPage = lazy(() => import("./features/admin/AuditLogPage"));
const CourseAdminPage = lazy(() => import("./features/admin/CourseAdminPage"));
const AdminHomePage = lazy(() => import("./features/admin/AdminHomePage"));
const AdminPeoplePage = lazy(() => import("./features/admin/AdminPeoplePage"));
const ReportsPage = lazy(() => import("./features/admin/ReportsPage"));
const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage"));
const AboutPage = lazy(() => import("./features/about/AboutPage"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage"));
const LabCheckinPage = lazy(() => import("./features/simLab/LabCheckinPage"));
const SimulationPage = lazy(() => import("./features/simulation/SimulationPage"));
const MyGradesPage = lazy(() => import("./features/grades/MyGradesPage"));
const GradeDetailPage = lazy(() => import("./features/grades/GradeDetailPage"));
const SimulationVisitPage = lazy(() => import("./features/simulationVisit/SimulationVisitPage"));
const TeachingPage = lazy(() => import("./features/teaching/TeachingPage"));

const VisitWorkspacePage = lazy(() => import("./features/visit/VisitWorkspacePage"));
const ReferralQueuePage = lazy(() => import("./features/scheduling/ReferralQueuePage"));

function LoginRoute() {
  const { session } = useAuth();
  if (!session) {
    preloadAfterSignIn();
    return <LoginPage />;
  }
  if (session.mustChangePassword) return <Navigate to="/change-password" replace />;
  if (session.activeRole === "patient") return <Navigate to="/portal" replace />;
  if (session.activeRole !== "student" && session.activeRole !== "instructor" && session.activeRole !== "admin") {
    return <LoginPage />;
  }
  if (session.activeRole === "admin" && !session.courseId) return <Navigate to="/admin" replace />;
  if (session.courseId) return <Navigate to={homePathFor(session.activeRole)} replace />;
  return <Navigate to="/select-course" replace />;
}

export default function App() {
  return (
    <DisplayPrefsProvider>
      <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<RouteFallback />}>
          <Routes>
            <Route path="/" element={<LoginRoute />} />
            <Route path="/portal/signup" element={<Navigate to="/" replace />} />
            <Route path="/portal/login" element={<Navigate to="/" replace />} />

            <Route element={<RequireAuth needsCourse={false} />}>
              <Route path="/change-password" element={<ChangePasswordPage />} />
              <Route path="/select-course" element={<SelectCoursePage />} />
            </Route>

            <Route element={<RequireAuth needsCourse={false} />}>
              <Route element={<AppShell />}>
                <Route path="/about" element={<AboutPage />} />
                <Route element={<RequireAuth roles={["patient"]} needsCourse={false} />}>
                  <Route path="/portal" element={<PatientPortalPage />} />
                </Route>
                <Route element={<RequireAuth roles={["admin"]} needsCourse={false} />}>
                  <Route path="/admin" element={<AdminHomePage />} />
                  <Route path="/admin/courses" element={<CourseAdminPage />} />
                  <Route path="/admin/people" element={<AdminPeoplePage />} />
                  <Route path="/admin/reports" element={<ReportsPage />} />
                  <Route path="/admin/activity" element={<AuditLogPage />} />
                </Route>

                <Route element={<RequireAuth roles={["student", "instructor", "course_coordinator", "admin"]} courseOptionalFor={["admin"]} />}>
                  <Route path="/patients/:patientId" element={<PatientChartPage />} />
                  <Route path="/simulations/:patientId" element={<SimulationVisitPage />} />
                  <Route path="/patients/:patientId/visit" element={<VisitWorkspacePage />} />
                </Route>
                <Route element={<RequireAuth roles={["instructor", "course_coordinator", "admin"]} courseOptionalFor={["admin"]} />}>
                  <Route path="/review/:noteId" element={<NoteReviewPage />} />
                </Route>

                <Route element={<RequireAuth />}>
                  <Route element={<RequireAuth roles={["student", "instructor", "course_coordinator"]} />}>
                    <Route path="/dashboard" element={<DashboardPage />} />
                  </Route>
                  <Route element={<RequireAuth roles={["student", "instructor", "course_coordinator"]} />}>
                    <Route path="/patients" element={<PatientListPage />} />
                    <Route path="/simulation" element={<SimulationPage />} />
                  </Route>
                  <Route element={<RequireAuth roles={["student", "instructor", "course_coordinator"]} />}>
                    <Route path="/referrals" element={<ReferralQueuePage />} />
                  </Route>

                  <Route element={<RequireAuth roles={["student"]} />}>
                    <Route path="/patients/:patientId/notes/:noteId" element={<NoteEditorPage />} />
                    <Route path="/simulations/:patientId/notes/:noteId" element={<NoteEditorPage />} />
                    <Route path="/my-activity" element={<AuditLogPage />} />
                    <Route path="/grades" element={<MyGradesPage />} />
                    <Route path="/grades/:patientId" element={<GradeDetailPage />} />
                  </Route>

                  <Route element={<RequireAuth roles={["instructor", "course_coordinator"]} />}>
                    <Route path="/review" element={<ReviewQueuePage />} />
                  </Route>

                  <Route element={<RequireAuth roles={["instructor", "course_coordinator"]} />}>
                    <Route path="/teaching" element={<TeachingPage />} />
                    <Route path="/audit" element={<AuditLogPage />} />
                  </Route>

                  <Route element={<RequireAuth roles={["admin", "course_coordinator"]} needsCourse={false} />}>
                    <Route path="/admin/roster" element={<RosterImportPage />} />
                  </Route>

                  <Route element={<RequireAuth roles={["instructor", "course_coordinator"]} />}>
                    <Route path="/cases" element={<CaseListPage />} />
                    <Route path="/cases/new" element={<CaseEditorPage />} />
                    <Route path="/cases/:caseId" element={<CaseEditorPage />} />
                    <Route path="/lab-checkin" element={<LabCheckinPage />} />
                  </Route>

                  <Route path="*" element={<NotFoundPage />} />
                </Route>
              </Route>
            </Route>
          </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </DisplayPrefsProvider>
  );
}
