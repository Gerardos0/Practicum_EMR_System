import { useEffect, useMemo } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Chip, LinearProgress, Paper, Stack, Typography,
} from "@mui/material";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import { Link as RouterLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { getPatient } from "../../api/patients";
import { listClinicalOrders, type ClinicalOrderRecord } from "../../api/chart";
import { listNotesForPatient } from "../../api/notes";
import { listInstructors } from "../../api/courses";
import type { ClinicalNote, Patient } from "../../types";
import { useSession } from "../auth/useSession";
import { can } from "../../utils/permissions";
import { canChartPatient } from "../chart/access";
import { useAsync } from "../../utils/useAsync";
import { formatDate, formatDateTime } from "../../utils/format";
import { utep } from "../../theme/tokens";
import PageError from "../../components/PageError";
import BackLink from "../../components/BackLink";
import { usePageHeading } from "../../components/usePageHeading";
import PatientBanner from "../patients/components/PatientBanner";
import { useChartTrack } from "../discipline/track";
import { GoalsPanel, MeasuresPanel, PlanOfCarePanel, TreatmentPanel } from "../therapy/TherapyPanels";
import { EditOrders, EnterOrders } from "../patients/components/PharmacyOrders";
import LabsTab from "../labs/LabsTab";
import SchedulingTab from "../scheduling/SchedulingTab";
import { templateName } from "../encounters/noteTemplates";
import VisitRail from "./VisitRail";
import RoomingPanel from "./RoomingPanel";
import { primaryAction, resolveOfficeVisit, type OfficeStepId, type OfficeVisit } from "./officeVisit";

const card = { p: 2.5, borderRadius: "16px" } as const;
const STEP_IDS: OfficeStepId[] = ["intake", "orders", "results", "measures", "goals", "treatment", "note", "sign", "followup"];

export default function VisitWorkspacePage() {
  const { patientId = "" } = useParams();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { user, activeRole, courseId } = useSession();
  const track = useChartTrack();
  const ordersEnabled = track === "pharmacy";

  const patient = useAsync(() => getPatient(activeRole, patientId), [patientId, activeRole]);
  const notes = useAsync(() => listNotesForPatient(activeRole, patientId), [patientId, activeRole]);
  const labCount = patient.data?.labs.length ?? 0;
  const orders = useAsync(
    () => (ordersEnabled ? listClinicalOrders(activeRole, patientId) : Promise.resolve([] as ClinicalOrderRecord[])),
    [patientId, activeRole, ordersEnabled, labCount],
  );
  const instructors = useAsync(() => (courseId ? listInstructors(courseId) : Promise.resolve([])), [courseId]);
  const p = patient.data;
  usePageHeading(p ? `Visit · ${p.lastName}, ${p.firstName}` : "Visit");

  useEffect(() => {
    if (p?.mode === "simulation") navigate(`/simulations/${p.id}`, { replace: true });
  }, [p, navigate]);

  const view = useMemo(() => {
    if (!p) return null;
    const names = new Map((instructors.data ?? []).map((row) => [row.id, row.fullName]));
    return resolveOfficeVisit(p, notes.data ?? [], orders.data ?? [], {
      ordersEnabled,
      track,
      instructorName: (id) => (id ? names.get(id) : undefined),
    });
  }, [p, notes.data, orders.data, ordersEnabled, track, instructors.data]);

  // Open on the step that needs doing, then stay there: finishing a step shouldn't pull the panel away
  // before the student sees it's done. They move on with Continue or the rail.
  useEffect(() => {
    if (view && !params.get("step")) setParams({ step: view.current }, { replace: true });
  }, [view, params, setParams]);

  if (patient.error) return <PageError error={patient.error} />;
  if (!p || !view || notes.loading) return <LinearProgress aria-label="Loading visit" />;

  const requested = params.get("step") as OfficeStepId | null;
  const selected = requested && view.steps.some((s) => s.id === requested) ? requested : view.current;
  const chartable = canChartPatient(activeRole, p, user.id);
  const canAct = chartable && can(activeRole, "encounter:advance");
  const action = primaryAction(view, selected, canAct);
  const selectStep = (id: OfficeStepId) => setParams({ step: id }, { replace: true });

  const setPatient = (next: Patient) => {
    patient.setData(next);
    notes.reload();
  };

  const run = () => {
    if (action.kind === "goto") return selectStep(action.step);
    if (action.kind === "note") {
      const target = view.visitNote ? view.visitNote.id : "new";
      navigate(`/patients/${p.id}/notes/${target}?from=visit`);
    }
  };

  const selectedStep = view.steps.find((s) => s.id === selected)!;
  const requiredSteps = view.steps.filter((s) => !s.optional);
  const doneCount = requiredSteps.filter((s) => s.state === "done").length;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
        <BackLink to={activeRole === "admin" ? "/admin" : "/patients"} label={activeRole === "admin" ? "Return to administration" : "Return to patients"} />
        <Button component={RouterLink} to={`/patients/${p.id}`} variant="outlined" size="small">Open full chart</Button>
      </Box>

      <PatientBanner patient={p} compact />

      <Paper sx={{ ...card, py: 2, display: "flex", gap: 2, flexWrap: "wrap", alignItems: "center" }}>
        <Box sx={{ flex: 1, minWidth: 220 }}>
          <Typography component="h2" variant="h6" sx={{ color: utep.navy }}>
            {view.visit?.type ?? p.encounter.type} · {formatDate(view.visit?.date ?? p.encounter.date)}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {p.chiefComplaint ? `Chief complaint: ${p.chiefComplaint}` : "No chief complaint recorded"}
          </Typography>
        </Box>
        <Chip
          label={view.finished ? "Visit closed" : `${doneCount} of ${requiredSteps.length} steps done`}
          sx={{ fontWeight: 700, bgcolor: view.finished || doneCount === requiredSteps.length ? "#E6F4EA" : utep.orangeSoft, color: view.finished || doneCount === requiredSteps.length ? "#0D652D" : utep.navy }}
        />
        {!chartable && <Chip variant="outlined" label="View only" />}
      </Paper>

      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", md: "280px 1fr" }, alignItems: "start" }}>
        <Paper sx={{ p: 1, borderRadius: "16px", position: { md: "sticky" }, top: { md: 80 } }}>
          <VisitRail steps={view.steps} selected={selected} onSelect={selectStep} />
        </Paper>

        <Box component="section" aria-labelledby="visit-step-heading" sx={{ minWidth: 0, display: "grid", gap: 2 }}>
          <Typography id="visit-step-heading" component="h2" variant="h5" sx={{ color: utep.navy, fontWeight: 700 }}>
            {selectedStep.label}
            {selectedStep.optional && <Typography component="span" sx={{ ml: 1, color: utep.ink2, fontSize: 14 }}>optional</Typography>}
          </Typography>
          <StepPanel
            step={selected} view={view} patient={p} notes={notes.data ?? []} canAct={canAct}
            onPatient={setPatient}
            onOrders={(rows) => orders.setData(rows)}
            reviewerName={(id) => instructors.data?.find((row) => row.id === id)?.fullName}
          />
        </Box>
      </Box>

      <Paper
        elevation={0}
        sx={{
          position: "sticky", bottom: 0, zIndex: 9, borderRadius: 0, mx: { xs: -2, md: -3 }, px: { xs: 2, md: 3 }, py: 1.5,
          borderTop: `1px solid ${utep.lineSoft}`, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap",
        }}
      >
        <Typography variant="body2" color="text.secondary" sx={{ flex: 1, minWidth: 200 }} role="status" aria-live="polite">
          {action.kind === "goto" && action.hint ? action.hint : `${selectedStep.label}: ${selectedStep.summary}`}
        </Typography>
        {action.kind !== "none" ? (
          <Button variant="contained" color="secondary" size="large" onClick={run}>
            {action.label}
          </Button>
        ) : (
          <Typography variant="subtitle2" sx={{ color: utep.navy }}>{action.label}</Typography>
        )}
      </Paper>
    </Box>
  );
}

function StepPanel({
  step, view, patient: p, notes, canAct, onPatient, onOrders, reviewerName,
}: {
  step: OfficeStepId;
  view: OfficeVisit;
  patient: Patient;
  notes: ClinicalNote[];
  canAct: boolean;
  onPatient: (patient: Patient) => void;
  onOrders: (rows: ClinicalOrderRecord[]) => void;
  reviewerName: (id?: string) => string | undefined;
}) {
  const visit = view.visit;
  if (!STEP_IDS.includes(step)) return null;

  if (step === "intake") {
    return <RoomingPanel patient={p} visit={visit} checks={view.rooming} canAct={canAct && !view.finished} onChange={onPatient} track={view.track} />;
  }

  if (step === "measures" || step === "goals" || step === "treatment") {
    const open = canAct && !view.finished;
    return (
      <Stack spacing={2}>
        {step === "measures" && (
          <>
            <Typography variant="body2" color="text.secondary">
              Record what you test today: range of motion, strength, special tests, and a standardized outcome score. Each result shows the last value beside it, so change over the episode is easy to see.
            </Typography>
            <MeasuresPanel patient={p} visit={visit} onChange={onPatient} canAct={open} />
          </>
        )}
        {step === "goals" && (
          <>
            <Typography variant="body2" color="text.secondary">
              Set measurable short- and long-term goals and the plan of care (frequency, duration, prognosis, planned interventions). On later visits, update each goal's progress here.
            </Typography>
            <GoalsPanel patient={p} onChange={onPatient} canAct={open} />
            <PlanOfCarePanel patient={p} onChange={onPatient} canAct={open} />
          </>
        )}
        {step === "treatment" && (
          <>
            <Typography variant="body2" color="text.secondary">
              Log each intervention with its minutes. Treatment is optional on an evaluation-only visit.
            </Typography>
            <TreatmentPanel patient={p} visit={visit} onChange={onPatient} canAct={open} />
          </>
        )}
      </Stack>
    );
  }

  if (step === "orders") {
    return (
      <Stack spacing={2}>
        <Typography variant="body2" color="text.secondary">
          Order only what the visit needs. Orders are optional; skip this step if none are needed.
        </Typography>
        <EnterOrders patient={p} onOrdersChanged={onOrders} />
        <Accordion disableGutters elevation={0} sx={{ "&:before": { display: "none" }, borderRadius: "16px !important" }}>
          <AccordionSummary expandIcon={<ExpandMoreRounded />}>
            <Typography variant="subtitle2">Change or cancel an order</Typography>
          </AccordionSummary>
          <AccordionDetails><EditOrders patient={p} onOrdersChanged={onOrders} /></AccordionDetails>
        </Accordion>
      </Stack>
    );
  }

  if (step === "results") {
    return (
      <Stack spacing={2}>
        <Typography variant="body2" color="text.secondary">
          {view.pendingLabs.length
            ? "Enter each result as it comes back. You can write and sign the note while results are pending."
            : "Results for this patient. Abnormal values are flagged H or L."}
        </Typography>
        <LabsTab patient={p} onChange={onPatient} />
      </Stack>
    );
  }

  if (step === "note") {
    const note = view.visitNote;
    const filled = note ? Object.entries(note.content ?? {}).filter(([, value]) => value?.trim()) : [];
    return (
      <Paper sx={card}>
        {!note ? (
          <Typography variant="body2">
            {view.track === "physical_therapy"
              ? "Write the daily note. Use Fill from chart to pull in today's measures, treatment minutes and goal status."
              : "Write the visit note when you've seen the patient. Use Fill from chart to pull in the vitals, allergies and results you just entered."}
          </Typography>
        ) : (
          <Stack spacing={1}>
            <Typography variant="body2" color="text.secondary">
              {templateName(note.templateId) || "Visit note"} · last saved {formatDateTime(note.updatedAt)}
              {note.status === "returned" && " · returned for revision"}
            </Typography>
            {note.status === "returned" && note.feedback.length > 0 && (
              <Alert severity="warning">Your instructor left {note.feedback.length} comment{note.feedback.length === 1 ? "" : "s"}. Open the note to see them.</Alert>
            )}
            {filled.length === 0 ? (
              <Typography variant="body2">Nothing written yet.</Typography>
            ) : filled.slice(0, 4).map(([key, value]) => (
              <Typography key={key} variant="body2" sx={{ display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                <strong style={{ textTransform: "capitalize" }}>{key.replace(/_/g, " ")}:</strong> {value}
              </Typography>
            ))}
            {!canAct && <Button component={RouterLink} to={`/patients/${p.id}/notes/${note.id}`} sx={{ alignSelf: "flex-start" }}>Read the note</Button>}
          </Stack>
        )}
      </Paper>
    );
  }

  if (step === "sign") {
    const note = view.visitNote;
    const assessment = p.mode === "assessment";
    const others = notes.filter((n) => n.id !== note?.id && n.encounterId === visit?.id && n.kind === "clarification");
    return (
      <Paper sx={card}>
        <Stack spacing={1}>
          {!note || note.status === "draft" ? (
            <Typography variant="body2">
              {assessment
                ? "When the note is complete, open it, choose your reviewing instructor under Send for co-signature, and submit. The note locks once you submit; later corrections are addenda."
                : "When the note is complete, open it and sign. After signing, corrections are addenda."}
            </Typography>
          ) : note.status === "returned" ? (
            <Alert severity="warning">Your instructor sent this note back. Revise it from the Note step, then sign and resubmit.</Alert>
          ) : note.status === "pending_review" ? (
            <Typography variant="body2">
              Submitted{note.signedAt ? ` ${formatDateTime(note.signedAt)}` : ""} to <strong>{reviewerName(note.routedToId) ?? "your instructor"}</strong>. Waiting for co-signature.
            </Typography>
          ) : (
            <Typography variant="body2">
              {note.status === "cosigned"
                ? `Co-signed${note.cosignedByName ? ` by ${note.cosignedByName}` : ""}${note.cosignedAt ? ` · ${formatDateTime(note.cosignedAt)}` : ""}.`
                : `Signed${note.signedAt ? ` · ${formatDateTime(note.signedAt)}` : ""}.`}
              {" "}Add an addendum from the note if something changes.
            </Typography>
          )}
          {note && note.status !== "draft" && (
            <Button component={RouterLink} to={`/patients/${p.id}/notes/${note.id}?from=visit`} sx={{ alignSelf: "flex-start" }}>Open the note</Button>
          )}
          {others.length > 0 && <Typography variant="caption" color="text.secondary">{others.length} clarification note{others.length === 1 ? "" : "s"} on this visit.</Typography>}
        </Stack>
      </Paper>
    );
  }

  // Follow-up
  return (
    <Stack spacing={2}>
      <Typography variant="body2" color="text.secondary">
        If the plan calls for it, book the follow-up visit or send a referral. Both stay on the chart.
      </Typography>
      <SchedulingTab patient={p} section="both" />
    </Stack>
  );
}
