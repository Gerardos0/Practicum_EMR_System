import { Box, Button, Paper, Typography } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import { useSession } from "../auth/useSession";
import { usePageHeading } from "../../components/usePageHeading";
import { SimulationBadge } from "../../components/SimulationMode";
import { simulation, utep } from "../../theme/tokens";
import { usePharmacyCourse } from "../patients/usePharmacyCourse";
import PatientListPage from "../patients/PatientListPage";
import PharmacyDashboard from "../dashboard/PharmacyDashboard";
import ReviewQueuePage from "../encounters/ReviewQueuePage";
import LabAssignmentStrip from "../simLab/LabAssignmentStrip";

/**
 * Everything simulation lives here: the live simulation patients with their clinic tabs,
 * the student's lab bed, and (for instructors) simulation notes to review. The dashboard,
 * patient lists and review queue show class work only.
 */
export default function SimulationPage() {
  usePageHeading("Simulation");
  const { activeRole } = useSession();
  const pharmacy = usePharmacyCourse();
  const isStudent = activeRole === "student";

  return (
    <Box sx={{ display: "grid", gap: 2.5 }}>
      <Paper
        component="section"
        aria-label="Simulation mode"
        sx={{
          borderRadius: "16px",
          boxShadow: "none",
          border: `2px solid ${simulation.red}`,
          borderTopWidth: 6,
          bgcolor: simulation.soft,
          px: { xs: 2, md: 2.5 },
          py: 2,
          display: "flex",
          alignItems: "center",
          gap: 2,
          flexWrap: "wrap",
        }}
      >
        <Box sx={{ flex: "1 1 320px" }}>
          <SimulationBadge label="Simulation mode" />
          <Typography sx={{ mt: 1, color: utep.navy, fontWeight: 600 }}>
            {isStudent
              ? "Live simulation patients only. Your class assignments stay on the Dashboard and in the patient list."
              : "Live simulation patients and simulation notes only. Class assignments stay on the Dashboard, Patients and the Review queue."}
          </Typography>
        </Box>
        {!isStudent && (
          <Button component={RouterLink} to="/cases" variant="contained" sx={{ bgcolor: simulation.red, "&:hover": { bgcolor: simulation.redDark } }}>
            Start a simulation
          </Button>
        )}
      </Paper>

      <LabAssignmentStrip />

      <Box component="section" aria-label="Simulation patients">
        <Typography component="h2" variant="h6" sx={{ color: utep.navy, fontSize: 16, mb: 1 }}>Simulation patients</Typography>
        {pharmacy ? <PharmacyDashboard scope="simulation" /> : <PatientListPage scope="simulation" />}
      </Box>

      {!isStudent && (
        <Box component="section" aria-label="Simulation notes">
          <Typography component="h2" variant="h6" sx={{ color: utep.navy, fontSize: 16, mb: 1 }}>Simulation notes</Typography>
          <ReviewQueuePage scope="simulation" />
        </Box>
      )}
    </Box>
  );
}
