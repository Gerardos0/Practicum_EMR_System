import { useEffect, useMemo, useState } from "react";
import { Alert, Box, Button, LinearProgress, Typography } from "@mui/material";
import { useNavigate, useParams } from "react-router-dom";
import { getPatient } from "../../api/patients";
import { recordPresence } from "../../api/chart";
import { listNotesForPatient } from "../../api/notes";
import { useSession } from "../auth/useSession";
import { canChartPatient, canEditSection } from "../chart/access";
import { useAsync } from "../../utils/useAsync";
import PageError from "../../components/PageError";
import { usePageHeading } from "../../components/usePageHeading";
import PatientBanner from "../patients/components/PatientBanner";
import { resolveVisitProgress, type VisitStepId } from "../patients/simulation";
import { utep } from "../../theme/tokens";
import VisitHeader from "./VisitHeader";
import VisitStepper from "./VisitStepper";
import VisitPanels from "./VisitPanels";

export default function SimulationVisitPage() {
  const { patientId = "" } = useParams();
  const navigate = useNavigate();
  const { user, activeRole } = useSession();
  // Panel stage is local only — unlocking the visit note must not skip the vitals form.
  const [panelStage, setPanelStage] = useState<VisitStepId>("vitals");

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

  // Keep notes in sync after vitals unlock the visit note step.
  useEffect(() => {
    if (!p?.simulationPhase) return;
    notes.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p?.simulationPhase]);

  const progress = useMemo(() => {
    if (!p) return null;
    return resolveVisitProgress(p, notes.data ?? [], user.id, {
      vitalsConfirmed: panelStage !== "vitals",
      chartChecked: panelStage === "document" || panelStage === "submit",
    });
  }, [p, notes.data, user.id, panelStage]);

  useEffect(() => {
    if (p && p.mode !== "simulation") {
      navigate(`/patients/${p.id}`, { replace: true });
    }
  }, [p, navigate]);

  // Only jump forward for note/submit states — never because vitals unlocked.
  useEffect(() => {
    if (!progress) return;
    if (progress.closed || progress.waitingOnInstructor) {
      // Syncs the local stage to server state once the visit closes; it settles after one render.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setPanelStage("submit");
      return;
    }
    if (progress.current === "document" || progress.current === "submit") {
      setPanelStage((prev) => (prev === "vitals" || prev === "chart" ? prev : progress.current));
    }
  }, [progress]);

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
  const canVitals = canEditSection(activeRole, p, "vitals", user.id);
  const vitalsUnlocked = (p.simulationPhase ?? "waiting_vitals") !== "waiting_vitals";
  const panelStep: VisitStepId =
    progress.closed || progress.waitingOnInstructor
      ? progress.current
      : panelStage === "vitals" || panelStage === "chart"
        ? panelStage
        : progress.current;

  let cta: { label: string; href?: string; action?: "mark-vitals" | "mark-chart" | "go-href" } | null = null;
  if (progress.closed) {
    const href = progress.cta?.href;
    cta = href ? { label: progress.cta?.label ?? "Visit closed", href, action: "go-href" } : { label: "Visit closed" };
  } else if (progress.waitingOnInstructor) {
    cta = { label: "Waiting for instructor sign-off" };
  } else if (panelStep === "vitals") {
    cta = vitalsUnlocked
      ? { label: "Continue to chart review", action: "mark-vitals" }
      : { label: "Add a vital below to continue" };
  } else if (panelStep === "chart") {
    cta = { label: "Continue to documentation", action: "mark-chart" };
  } else if (progress.cta?.href) {
    cta = { label: progress.cta.label, href: progress.cta.href, action: "go-href" };
  } else if (progress.cta) {
    cta = { label: progress.cta.label };
  }
  const ctaEnabled = Boolean(cta && (cta.href || cta.action === "mark-vitals" || cta.action === "mark-chart" || cta.action === "go-href"));

  const runCta = () => {
    if (!cta) return;
    if (cta.action === "mark-vitals") {
      setPanelStage("chart");
      return;
    }
    if (cta.action === "mark-chart") {
      setPanelStage("document");
      return;
    }
    if (cta.href) navigate(cta.href);
  };

  const onPatientChange = (next: typeof p) => {
    // Chart-edit responses omit viewerStation; keep the assignment so the nurse is not kicked out mid-vitals.
    patient.setData({
      ...next,
      viewerStation: next.viewerStation ?? p.viewerStation,
    });
    notes.reload();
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
          {panelStep === "vitals" && canVitals && (
            <Alert severity="info">
              {vitalsUnlocked
                ? "Vitals unlocked the visit note. Add any remaining vitals or lung sounds, then continue."
                : "Review the patient below, then add at least one vital (BP is typical). That unlocks the visit note."}
            </Alert>
          )}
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
          step={panelStep}
          closed={progress.closed}
          patient={p}
          onChange={onPatientChange}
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
            {panelStep === "vitals"
              ? (vitalsUnlocked ? "Stay here to add more vitals, then continue." : "Record vitals to unlock the visit note.")
              : `Next: ${progress.steps.find((step) => step.id === panelStep)?.label ?? "Finish visit"}`}
          </Typography>
          <Button
            variant="contained"
            color="secondary"
            disabled={!ctaEnabled}
            onClick={runCta}
          >
            {cta.label}
          </Button>
        </Box>
      )}
    </Box>
  );
}
