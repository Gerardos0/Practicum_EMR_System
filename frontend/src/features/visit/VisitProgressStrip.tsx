import { Box, Button, Paper, Typography } from "@mui/material";
import CheckRounded from "@mui/icons-material/CheckRounded";
import { Link as RouterLink } from "react-router-dom";
import { listClinicalOrders, type ClinicalOrderRecord } from "../../api/chart";
import type { ClinicalNote, Patient } from "../../types";
import { useSession } from "../auth/useSession";
import { useAsync } from "../../utils/useAsync";
import { utep } from "../../theme/tokens";
import { visuallyHidden } from "../../utils/visuallyHidden";
import { resolveOfficeVisit } from "./officeVisit";
import type { ChartTrack } from "../discipline/track";

/** One line on the chart: where this visit stands, and the way back into the guided visit. */
export default function VisitProgressStrip({
  patient: p, notes, ordersEnabled, track,
}: { patient: Patient; notes: ClinicalNote[]; ordersEnabled: boolean; track?: ChartTrack }) {
  const { activeRole } = useSession();
  const orders = useAsync(
    () => (ordersEnabled ? listClinicalOrders(activeRole, p.id) : Promise.resolve([] as ClinicalOrderRecord[])),
    [p.id, activeRole, ordersEnabled, p.labs.length],
  );
  if (p.mode === "simulation") return null;
  const view = resolveOfficeVisit(p, notes, orders.data ?? [], { ordersEnabled, track });
  const required = view.steps.filter((s) => !s.optional);
  const done = required.filter((s) => s.state === "done").length;
  const current = view.steps.find((s) => s.id === view.current);
  const begun = view.steps.some((s) => s.state === "done" || s.state === "waiting");
  const label = view.finished ? "View visit" : begun ? "Continue visit" : "Start visit";

  return (
    <Paper
      component="section"
      aria-label="Visit progress"
      sx={{ mt: 2, px: 2, py: 1.25, borderRadius: "14px", display: "flex", alignItems: "center", gap: 2, flexWrap: "wrap" }}
    >
      <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0, display: "flex", gap: 0.5, alignItems: "center", flexWrap: "wrap" }}>
        {view.steps.map((step) => {
          const isDone = step.state === "done";
          const isCurrent = step.id === view.current && !view.finished;
          return (
            <Box
              component="li"
              key={step.id}
              title={`${step.label}: ${step.summary}`}
              sx={{
                display: "flex", alignItems: "center", gap: 0.5, px: 1, py: 0.25, borderRadius: 1, fontSize: 12.5, fontWeight: 700,
                bgcolor: isDone ? "#E6F4EA" : isCurrent ? utep.orangeSoft : "transparent",
                color: isDone ? "#0D652D" : isCurrent ? utep.navy : utep.ink2,
                border: `1px solid ${isDone ? "#A8D5B5" : isCurrent ? utep.orange : utep.lineSoft}`,
              }}
            >
              {isDone && <CheckRounded sx={{ fontSize: 14 }} aria-hidden />}
              {step.label}
              <Box component="span" sx={visuallyHidden}>
                {isDone ? " (done)" : isCurrent ? " (up next)" : step.optional ? " (optional)" : ""}
              </Box>
            </Box>
          );
        })}
      </Box>
      <Typography variant="body2" color="text.secondary" sx={{ flex: 1, minWidth: 160 }}>
        {view.finished
          ? `Visit ${view.status.toLowerCase()}`
          : `${done} of ${required.length} steps done${current ? ` · next: ${current.label.toLowerCase()}` : ""}`}
      </Typography>
      <Button component={RouterLink} to={`/patients/${p.id}/visit`} variant="contained" color="secondary">
        {label}
      </Button>
    </Paper>
  );
}
