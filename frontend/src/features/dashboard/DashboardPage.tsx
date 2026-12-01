import { Alert, Box, LinearProgress } from "@mui/material";
import { useSession } from "../auth/useSession";
import { usePageHeading } from "../../components/usePageHeading";
import { usePharmacyCourse } from "../patients/usePharmacyCourse";
import StudentDashboard from "./StudentDashboard";
import InstructorDashboard from "./InstructorDashboard";
import PharmacyDashboard from "./PharmacyDashboard";

export default function DashboardPage() {
  const { activeRole } = useSession();
  const pharmacy = usePharmacyCourse();
  usePageHeading("Dashboard");

  if (pharmacy && (activeRole === "instructor" || activeRole === "course_coordinator")) {
    // Pharmacy courses keep the caseload summary above the pharmacy worklist for teaching staff.
    return (
      <Box sx={{ display: "grid", gap: 2.5 }}>
        <InstructorDashboard />
        <PharmacyDashboard />
      </Box>
    );
  }
  if (pharmacy && activeRole === "student") {
    // Pharmacy students work from the medication worklist. Above it, only the student counts: the
    // worklist already lists their assigned and practice cases, so the dashboard's case lists would repeat them.
    return (
      <Box sx={{ display: "grid", gap: 2.5 }}>
        <StudentDashboard caseLists={false} />
        <PharmacyDashboard />
      </Box>
    );
  }
  if (activeRole === "student") return <StudentDashboard />;
  if (activeRole === "instructor" || activeRole === "course_coordinator") return <InstructorDashboard />;

  return (
    <Box>
      <Alert severity="info">Use the sidebar to open patients, roster, or the activity log.</Alert>
      <LinearProgress sx={{ mt: 2, visibility: "hidden" }} />
    </Box>
  );
}
