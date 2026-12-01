import { useEffect, useMemo, useState } from "react";
import { Alert, Box, Button, LinearProgress, Typography } from "@mui/material";
import { useNavigate, useParams } from "react-router-dom";
import { getPatient } from "../../api/patients";
import { recordPresence } from "../../api/chart";
import { listNotesForPatient } from "../../api/notes";
import { useSession } from "../auth/useSession";
import { canChartPatient } from "../chart/access";
import { useAsync } from "../../utils/useAsync";
import PageError from "../../components/PageError";
import { usePageHeading } from "../../components/usePageHeading";
import PatientBanner from "../patients/components/PatientBanner";
import { resolveVisitProgress } from "../patients/simulation";
import { utep } from "../../theme/tokens";
import VisitHeader from "./VisitHeader";
import VisitStepper from "./VisitStepper";
import VisitPanels from "./VisitPanels";

export default function SimulationVisitPage() {
  const { patientId = "" } = useParams();
  const navigate = useNavigate();
  const { user, activeRole } = useSession();
  const [reviewed, setReviewed] = useState(false);
  const [chartChecked, setChartChecked] = useState(false);

  const patient = useAsync(() => getPatient(activeRole, patientId), [patientId, activeRole]);
  const notes = useAsync(() => listNotesForPatient(activeRole, patientId), [patientId, activeRole]);
  const p = patient.data;
  usePageHeading(p ? `Visit · ${p.lastName}, ${p.firstName}` : "Simulation visit");

  useEffect(() => {
    if (!p?.id || p.mode !== "simulation") return;
    let lastInput = Date.now();
    const mark = () => { lastInput = Date.now(); };
    window.addEventListener("pointerdown", mark);
    window.addEventListener("pointermove", mark);
    window.addEventListener("keydown", mark);
    const beat = () => {
      const active = document.visibilityState === "visible" && Date.now() - lastInput < 60_000;
      if (!active) return;
      recordPresence(activeRole, patientId).catch(() => undefined);
    };
    beat();
    const timer = window.setInterval(beat, 25_000);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("pointerdown", mark);
      window.removeEventListener("pointermove", mark);
      window.removeEventListener("keydown", mark);
    };
  }, [p?.id, p?.mode, patientId, activeRole]);

  const progress = useMemo(() => {
    if (!p) return null;
    return resolveVisitProgress(p, notes.data ?? [], user.id, { reviewed, chartChecked });
  }, [p, notes.data, user.id, reviewed, chartChecked]);

  useEffect(() => {
    if (p && p.mode !== "simulation") {
      navigate(`/patients/${p.id}`, { replace: true });
    }
  }, [p, navigate]);

  if (patient.error) return <PageError error={patient.error} />;
  if (!p || !progress) return <LinearProgress aria-label="Loading simulation visit" />;

  if (p.mode !== "simulation") {
    return <LinearProgress aria-label="Opening patient chart" />;
  }

  if (activeRole === "student" && !p.viewerStation) {
    return (
      <Box sx={{ p: 2 }}>
        <PageError error={new Error("You are not assigned to this simulation.")} />
      </Box>
    );
  }

  const chartable = canChartPatient(activeRole, p, user.id);
  const cta = progress.cta;

  const runCta = () => {
    if (!cta) return;
    if (cta.action === "mark-reviewed") {
      setReviewed(true);
      return;
    }
    if (cta.action === "mark-chart") {
      setChartChecked(true);
      return;
    }
    if (cta.href) navigate(cta.href);
  };

  return (
    <Box sx={{ minHeight: "100%", display: "flex", flexDirection: "column", bgcolor: utep.page }}>
      <VisitHeader patient={p} />

      <Box sx={{ px: { xs: 1.5, md: 2.5 }, py: 2, display: "grid", gap: 2, flex: 1 }}>
        <PatientBanner patient={p} compact />

        <Box
          sx={{
            p: 1.5, borderRadius: "16px", bgcolor: "#fff",
            boxShadow: `inset 0 0 0 1px ${utep.lineSoft}`,
            display: "grid", gap: 1.5,
          }}
        >
          <VisitStepper steps={progress.steps} />
          {progress.waitingOnInstructor && (
            <Alert severity="success">
              Visit note submitted. Waiting for your instructor to sign it off.
            </Alert>
          )}
          {progress.closed && (
            <Alert severity="info">
              This visit note is closed. Use a clarification note if something new comes up.
            </Alert>
          )}
          {!chartable && activeRole === "student" && (
            <Alert severity="warning">This simulation is view-only for your station right now.</Alert>
          )}
        </Box>

        <VisitPanels
          step={progress.current}
          patient={p}
          onChange={patient.setData}
        />
      </Box>

      {cta && (
        <Box
          sx={{
            position: "sticky", bottom: 0, zIndex: 9,
            px: { xs: 1.5, md: 2.5 }, py: 1.5,
            bgcolor: "#fff",
            borderTop: `1px solid ${utep.lineSoft}`,
            display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap",
          }}
        >
          <Typography variant="body2" color="text.secondary" sx={{ flex: 1, minWidth: 180 }}>
            Next: {progress.steps.find((step) => step.current)?.label ?? "Finish visit"}
          </Typography>
          <Button
            variant="contained"
            color="secondary"
            disabled={!cta.href && !cta.action}
            onClick={runCta}
          >
            {cta.label}
          </Button>
        </Box>
      )}
    </Box>
  );
}
