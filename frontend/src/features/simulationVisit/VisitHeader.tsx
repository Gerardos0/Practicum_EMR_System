import { Box, Button, Chip, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import type { Patient } from "../../types";
import { phaseChip } from "../patients/simulation";
import { homePathFor } from "../../utils/permissions";
import { useSession } from "../auth/useSession";
import { simulation as sim, utep } from "../../theme/tokens";
import { SimulationBadge } from "../../components/SimulationMode";

export default function VisitHeader({ patient }: { patient: Patient }) {
  const navigate = useNavigate();
  const { activeRole } = useSession();
  const phase = phaseChip(patient.simulationPhase);
  const station = patient.viewerStation;

  return (
    <Box
      component="header"
      sx={{
        position: "sticky", top: 0, zIndex: 10,
        px: { xs: 1.5, md: 2.5 }, py: 1.25,
        display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap",
        bgcolor: utep.navy, color: "#fff",
        borderBottom: `4px solid ${sim.red}`,
      }}
    >
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <SimulationBadge label="Simulation mode" sx={{ mb: 0.5 }} />
        <Typography component="h1" sx={{ fontSize: { xs: 18, md: 20 }, fontWeight: 800, lineHeight: 1.2 }}>
          {patient.lastName}, {patient.firstName}
          <Typography component="span" sx={{ ml: 1, fontSize: 14, fontWeight: 600, opacity: 0.85 }}>
            MRN {patient.mrn}
          </Typography>
        </Typography>
      </Box>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        {station && (
          <Chip
            size="small"
            label={`You are the ${station}`}
            sx={{ bgcolor: utep.orange, color: utep.navy, fontWeight: 700 }}
          />
        )}
        <Chip
          size="small"
          label={phase.label}
          sx={{ bgcolor: phase.bgcolor, color: phase.color, fontWeight: 700 }}
        />
        <Button
          size="small"
          variant="outlined"
          onClick={() => navigate(activeRole === "admin" ? homePathFor(activeRole) : "/simulation")}
          sx={{
            color: "#fff", borderColor: "rgba(255,255,255,0.45)",
            "&:hover": { borderColor: "#fff", bgcolor: "rgba(255,255,255,0.08)" },
          }}
        >
          {activeRole === "admin" ? "Exit to classroom" : "Exit to Simulation"}
        </Button>
      </Box>
    </Box>
  );
}
