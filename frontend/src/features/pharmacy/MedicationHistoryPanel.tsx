import { useState } from "react";
import { Alert, Box, Button, Chip, MenuItem, Paper, Stack, TextField, Typography } from "@mui/material";
import CheckCircleRounded from "@mui/icons-material/CheckCircleRounded";
import type { Medication, Patient, ReconcileStatus, Visit } from "../../types";
import { RECONCILE_OPTIONS, activeMeds, reconciledThisVisit } from "./medicationHistory";
import { reconcileMedication } from "../../api/chart";
import { markVisitReview } from "../../api/patients";
import { useSession } from "../auth/useSession";
import { formatDateTime } from "../../utils/format";
import { utep } from "../../theme/tokens";

const card = { p: 2.5, borderRadius: "16px" } as const;

/**
 * Pharmacy medication history: for each active medication, what the patient says they actually take.
 * Once every medication is reconciled, the student completes the history for the visit.
 */
export default function MedicationHistoryPanel({
  patient: p, visit, canAct, onChange,
}: { patient: Patient; visit: Visit | undefined; canAct: boolean; onChange: (patient: Patient) => void }) {
  const { activeRole } = useSession();
  const meds = activeMeds(p);
  const done = meds.filter((m) => reconciledThisVisit(m, visit)).length;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const complete = async () => {
    setBusy(true);
    setError("");
    try {
      onChange(await markVisitReview(activeRole, p.id, "medications"));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Paper sx={card}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap", mb: 1 }}>
        <Typography component="h2" variant="h6" sx={{ color: utep.navy, fontSize: 18, flex: 1 }}>Medication history</Typography>
        {visit?.medsReviewedAt ? (
          <Typography variant="body2" sx={{ display: "flex", alignItems: "center", gap: 0.5, color: "#0D652D", fontWeight: 600 }}>
            <CheckCircleRounded sx={{ fontSize: 18 }} aria-hidden />
            Completed{visit.medsReviewedByName ? ` by ${visit.medsReviewedByName}` : ""} · {formatDateTime(visit.medsReviewedAt)}
          </Typography>
        ) : (
          <Typography variant="body2" color="text.secondary">{done} of {meds.length} reconciled</Typography>
        )}
      </Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Ask about each medication: how they take it, missed doses, side effects. Ask about over-the-counter products and supplements too, and add any the list is missing.
      </Typography>
      {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 1.5 }}>{error}</Alert>}
      {meds.length === 0 ? (
        <Typography variant="body2" sx={{ mb: 1.5 }}>No active medications on the list.</Typography>
      ) : (
        <Stack spacing={1.25} sx={{ mb: 2 }}>
          {meds.map((med) => (
            <MedRow key={med.id} med={med} patientId={p.id} visit={visit} canAct={canAct} onChange={onChange} />
          ))}
        </Stack>
      )}
      {canAct && !visit?.medsReviewedAt && (
        <Button variant="contained" color="secondary" disabled={busy || done < meds.length} onClick={complete}>
          Complete medication history
        </Button>
      )}
      {canAct && !visit?.medsReviewedAt && done < meds.length && (
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1 }}>
          Reconcile each medication first.
        </Typography>
      )}
    </Paper>
  );
}

function MedRow({ med, patientId, visit, canAct, onChange }: {
  med: Medication; patientId: string; visit: Visit | undefined; canAct: boolean; onChange: (patient: Patient) => void;
}) {
  const { activeRole } = useSession();
  const reconciled = reconciledThisVisit(med, visit);
  const [status, setStatus] = useState<ReconcileStatus>(med.reconcileStatus ?? "taking_as_prescribed");
  const [note, setNote] = useState(med.reconcileNote ?? "");
  const [editing, setEditing] = useState(!reconciled);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const needsNote = status !== "taking_as_prescribed";

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      onChange(await reconcileMedication(activeRole, patientId, med.id, { status, note: note.trim() || undefined }));
      setEditing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const label = RECONCILE_OPTIONS.find((o) => o.id === med.reconcileStatus)?.label;
  return (
    <Box role="group" aria-label={`Medication history: ${med.name}`} sx={{ p: 1.5, border: `1px solid ${utep.lineSoft}`, borderRadius: 1.5 }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Box sx={{ flex: 1, minWidth: 200 }}>
          <Typography variant="body2" sx={{ fontWeight: 700 }}>{med.name} <Box component="span" sx={{ fontWeight: 400 }}>{[med.dose, med.route, med.frequency].filter(Boolean).join(" · ")}</Box></Typography>
          {med.indication && <Typography variant="caption" color="text.secondary">For {med.indication}</Typography>}
        </Box>
        {reconciled && !editing && (
          <>
            <Chip size="small" label={label} sx={{ fontWeight: 700, bgcolor: med.reconcileStatus === "taking_as_prescribed" ? "#E6F4EA" : "#FEF7E0", color: med.reconcileStatus === "taking_as_prescribed" ? "#0D652D" : "#7A4F01" }} />
            {canAct && <Button size="small" onClick={() => setEditing(true)}>Change</Button>}
          </>
        )}
      </Box>
      {reconciled && !editing && med.reconcileNote && <Typography variant="body2" sx={{ mt: 0.75 }}>{med.reconcileNote}</Typography>}
      {canAct && editing && (
        <Box sx={{ mt: 1.25, display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", md: "220px 1fr auto" }, alignItems: "start" }}>
          <TextField select size="small" label="Patient reports" value={status} onChange={(e) => setStatus(e.target.value as ReconcileStatus)}>
            {RECONCILE_OPTIONS.map((o) => <MenuItem key={o.id} value={o.id}>{o.label}</MenuItem>)}
          </TextField>
          <TextField size="small" label={needsNote ? "How they take it, or why they stopped" : "Note (optional)"} value={note}
            onChange={(e) => setNote(e.target.value)} required={needsNote} />
          <Button variant="outlined" disabled={busy || (needsNote && !note.trim())} onClick={save}>Save</Button>
        </Box>
      )}
      {!canAct && !reconciled && <Typography variant="caption" color="text.secondary">Not reconciled this visit.</Typography>}
      {error && <Alert severity="error" sx={{ mt: 1 }} onClose={() => setError("")}>{error}</Alert>}
    </Box>
  );
}
