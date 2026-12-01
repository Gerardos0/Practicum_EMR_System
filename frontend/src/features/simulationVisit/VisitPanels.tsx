import { useState } from "react";
import {
  Alert, Autocomplete, Box, Button, MenuItem, Paper, Stack, Table, TableBody, TableCell,
  TableHead, TableRow, TextField, Typography,
} from "@mui/material";
import type { LungSoundFinding, LungSoundLocation, Patient } from "../../types";
import { addLungSound, addVital, markLungSoundEnteredInError, markVitalEnteredInError } from "../../api/chart";
import { useSession } from "../auth/useSession";
import { canEditSection } from "../chart/access";
import { formatDate, formatDateTime } from "../../utils/format";
import { utep } from "../../theme/tokens";
import MedicationsTab from "../medications/MedicationsTab";
import LabsTab from "../labs/LabsTab";
import type { VisitStepId } from "../patients/simulation";

const card = { p: 2.5, borderRadius: "16px" } as const;
const titleSx = { color: utep.navy, fontSize: 18, mb: 1.5 } as const;
const VITAL_LABELS = ["BP", "Pulse", "Pain", "Temperature", "Respiratory rate", "SpO2", "Weight"];
const LUNG_LOCATIONS: LungSoundLocation[] = ["RUL", "RML", "RLL", "LUL", "LLL"];
const LUNG_FINDINGS: LungSoundFinding[] = ["clear", "crackles", "wheeze", "diminished", "rhonchi", "other"];

interface Props {
  step: VisitStepId;
  /** The visit note is co-signed. The simulation is over for this patient. */
  closed?: boolean;
  patient: Patient;
  onChange: (patient: Patient) => void;
}

export default function VisitPanels({ step, closed, patient: p, onChange }: Props) {
  if (closed) {
    return (
      <Paper sx={card}>
        <Typography component="h2" variant="h6" sx={titleSx}>Visit complete</Typography>
        <Typography variant="body2" color="text.secondary">
          The visit note was co-signed, so this simulation visit is closed. The student&apos;s score and feedback show on My grades.
          Use a clarification note only if something new comes up.
        </Typography>
      </Paper>
    );
  }
  if (step === "review" || step === "vitals") {
    return (
      <Box sx={{ display: "grid", gap: 2.5 }}>
        <ReviewPanel patient={p} />
        <VitalsPanel patient={p} onChange={onChange} />
      </Box>
    );
  }
  if (step === "chart") {
    return (
      <Box sx={{ display: "grid", gap: 2.5 }}>
        {/* Keep vitals editable here so a skip never blocks more entries. */}
        <VitalsPanel patient={p} onChange={onChange} />
        <MedicationsTab patient={p} onChange={onChange} />
        <LabsTab patient={p} onChange={onChange} />
        {p.problems.length > 0 && (
          <Paper sx={card}>
            <Typography component="h2" variant="h6" sx={titleSx}>Problems</Typography>
            <Stack spacing={0.75}>
              {p.problems.map((item) => (
                <Typography key={item.id ?? item.code} variant="body2">
                  <strong>{item.code}</strong> — {item.description}
                  {item.since ? ` (since ${item.since})` : ""}
                </Typography>
              ))}
            </Stack>
          </Paper>
        )}
      </Box>
    );
  }
  if (step === "document" || step === "submit") {
    return (
      <Paper sx={card}>
        <Typography component="h2" variant="h6" sx={titleSx}>
          {step === "submit" ? "Submit for sign-off" : "Document the visit"}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {step === "submit"
            ? "Your visit note is ready for instructor review. Stay on this visit until they co-sign, or open a clarification after it closes."
            : "Open the visit note, document the encounter, then submit it. Your instructor signs it off."}
        </Typography>
      </Paper>
    );
  }
  return null;
}

function ReviewPanel({ patient: p }: { patient: Patient }) {
  return (
    <Box sx={{ display: "grid", gap: 2.5 }}>
      <Paper sx={card}>
        <Typography component="h2" variant="h6" sx={titleSx}>Chief complaint</Typography>
        <Typography variant="body2">{p.chiefComplaint || "Not documented"}</Typography>
        {p.hpi && (
          <Box sx={{ mt: 1.5 }}>
            <Typography variant="subtitle2">HPI</Typography>
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{p.hpi}</Typography>
          </Box>
        )}
      </Paper>

      <Paper sx={card}>
        <Typography component="h2" variant="h6" sx={titleSx}>Allergies</Typography>
        {p.allergies.length === 0 ? (
          <Typography variant="body2" color="text.secondary">None documented</Typography>
        ) : (
          <Typography variant="body2" sx={{ color: utep.alert, fontWeight: 700 }}>
            {p.allergies.map((item) => (
              item.reaction ? `${item.substance} (${item.reaction})` : item.substance
            )).join(", ")}
          </Typography>
        )}
      </Paper>

      <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: { xs: "1fr", md: "1fr 1fr" } }}>
        <Paper sx={card}>
          <Typography component="h2" variant="h6" sx={titleSx}>History</Typography>
          <Stack spacing={1}>
            <HistoryLine label="Past medical" value={p.pastMedicalHistory} />
            <HistoryLine label="Surgical" value={p.surgicalHistory} />
            <HistoryLine label="Family" value={p.familyHistory} />
            <HistoryLine label="Social" value={p.socialHistory} />
          </Stack>
        </Paper>
        <Paper sx={card}>
          <Typography component="h2" variant="h6" sx={titleSx}>Safety & consent</Typography>
          <Stack spacing={0.75}>
            <Typography variant="body2"><strong>Code status:</strong> {p.codeStatus || "Not documented"}</Typography>
            {p.advanceDirectiveNotes && (
              <Typography variant="body2"><strong>Advance directives:</strong> {p.advanceDirectiveNotes}</Typography>
            )}
            <Typography variant="body2">
              <strong>HIPAA:</strong>{" "}
              {p.hipaaOnFile
                ? `On file${p.hipaaSignedAt ? ` (${formatDate(p.hipaaSignedAt)})` : ""}`
                : "Not on file"}
            </Typography>
            {p.emergencyContact?.name && (
              <Typography variant="body2">
                <strong>Emergency:</strong>{" "}
                {[p.emergencyContact.name, p.emergencyContact.relationship, p.emergencyContact.phone]
                  .filter(Boolean)
                  .join(" · ")}
              </Typography>
            )}
          </Stack>
        </Paper>
      </Box>
    </Box>
  );
}

function HistoryLine({ label, value }: { label: string; value?: string }) {
  return (
    <Box>
      <Typography variant="subtitle2">{label}</Typography>
      <Typography variant="body2" color={value ? "text.primary" : "text.secondary"} sx={{ whiteSpace: "pre-wrap" }}>
        {value || "Not documented"}
      </Typography>
    </Box>
  );
}

export function VitalsPanel({
  patient: p, onChange, intro = "Record vitals and lung sounds before the visit note opens. BP is usually the first entry.",
}: { patient: Patient; onChange: (patient: Patient) => void; intro?: string }) {
  const { user, activeRole } = useSession();
  const [vital, setVital] = useState({ label: "", value: "" });
  const [lung, setLung] = useState({ location: "RUL" as LungSoundLocation, finding: "clear" as LungSoundFinding, notes: "" });
  const [error, setError] = useState("");
  const canVitals = canEditSection(activeRole, p, "vitals", user.id);
  const canLungs = canEditSection(activeRole, p, "lung_sounds", user.id);
  const recorded = (p.vitals ?? []).filter((row) => (row.status ?? "recorded") === "recorded");
  const lungs = (p.lungSounds ?? []).filter((row) => (row.status ?? "recorded") === "recorded");

  return (
    <Box sx={{ display: "grid", gap: 2.5 }}>
      {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
      {intro && <Alert severity="info">{intro}</Alert>}
      {!canVitals && p.mode === "simulation" && (
        <Alert severity="warning">
          Only the assigned nurse (or an instructor) can record vitals here.
          {p.viewerStation ? ` You are signed in as the ${p.viewerStation}.` : " You are not assigned to a station on this simulation."}
        </Alert>
      )}

      <Paper sx={card}>
        <Typography component="h2" variant="h6" sx={titleSx}>Vitals</Typography>
        {recorded.length === 0 ? (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>None recorded yet</Typography>
        ) : (
          <Table size="small" sx={{ mb: 1.5 }}>
            <TableHead>
              <TableRow>
                <TableCell>Label</TableCell>
                <TableCell>Value</TableCell>
                <TableCell>Recorded</TableCell>
                {canVitals && <TableCell />}
              </TableRow>
            </TableHead>
            <TableBody>
              {recorded.map((row) => (
                <TableRow key={row.id ?? `${row.label}-${row.recordedAt}`}>
                  <TableCell>{row.label}</TableCell>
                  <TableCell>{row.value}</TableCell>
                  <TableCell>
                    {[row.recordedByName, row.recordedAt ? formatDateTime(row.recordedAt) : ""]
                      .filter(Boolean)
                      .join(" · ")}
                  </TableCell>
                  {canVitals && row.id && (
                    <TableCell>
                      <Button
                        size="small"
                        color="error"
                        onClick={async () => {
                          try { onChange(await markVitalEnteredInError(activeRole, p.id, row.id!)); }
                          catch (e) { setError((e as Error).message); }
                        }}
                      >
                        Entered in error
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {canVitals && (
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <Autocomplete
              freeSolo
              options={VITAL_LABELS}
              inputValue={vital.label}
              onInputChange={(_, value) => setVital({ ...vital, label: value })}
              renderInput={(params) => <TextField {...params} size="small" label="Label" placeholder="BP" />}
              sx={{ minWidth: 160 }}
            />
            <TextField
              size="small"
              label="Value"
              placeholder={vital.label === "BP" ? "128/82 mmHg" : ""}
              value={vital.value}
              onChange={(e) => setVital({ ...vital, value: e.target.value })}
            />
            <Button
              variant="contained"
              color="secondary"
              onClick={async () => {
                try {
                  onChange(await addVital(activeRole, p.id, vital));
                  setVital({ label: "", value: "" });
                } catch (e) { setError((e as Error).message); }
              }}
            >
              Add vital
            </Button>
          </Stack>
        )}
      </Paper>

      <Paper sx={card}>
        <Typography component="h2" variant="h6" sx={titleSx}>Lung sounds</Typography>
        {lungs.length === 0 ? (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>None documented</Typography>
        ) : (
          <Table size="small" sx={{ mb: 1.5 }}>
            <TableHead>
              <TableRow>
                <TableCell>Location</TableCell>
                <TableCell>Finding</TableCell>
                <TableCell>Notes</TableCell>
                <TableCell>Recorded</TableCell>
                {canLungs && <TableCell />}
              </TableRow>
            </TableHead>
            <TableBody>
              {lungs.map((row) => (
                <TableRow key={row.id ?? `${row.location}-${row.finding}-${row.recordedAt}`}>
                  <TableCell>{row.location}</TableCell>
                  <TableCell sx={{ textTransform: "capitalize" }}>{row.finding}</TableCell>
                  <TableCell>{row.notes || "—"}</TableCell>
                  <TableCell>
                    {[row.recordedByName, row.recordedAt ? formatDateTime(row.recordedAt) : ""]
                      .filter(Boolean)
                      .join(" · ")}
                  </TableCell>
                  {canLungs && row.id && (
                    <TableCell>
                      <Button
                        size="small"
                        color="error"
                        onClick={async () => {
                          try { onChange(await markLungSoundEnteredInError(activeRole, p.id, row.id!)); }
                          catch (e) { setError((e as Error).message); }
                        }}
                      >
                        Entered in error
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {canLungs && (
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <TextField
              select size="small" label="Location" value={lung.location}
              onChange={(e) => setLung({ ...lung, location: e.target.value as LungSoundLocation })}
              sx={{ minWidth: 120 }}
            >
              {LUNG_LOCATIONS.map((item) => <MenuItem key={item} value={item}>{item}</MenuItem>)}
            </TextField>
            <TextField
              select size="small" label="Finding" value={lung.finding}
              onChange={(e) => setLung({ ...lung, finding: e.target.value as LungSoundFinding })}
              sx={{ minWidth: 140 }}
            >
              {LUNG_FINDINGS.map((item) => <MenuItem key={item} value={item}>{item}</MenuItem>)}
            </TextField>
            <TextField
              size="small" label="Notes" value={lung.notes}
              onChange={(e) => setLung({ ...lung, notes: e.target.value })}
              sx={{ flex: 1 }}
            />
            <Button
              variant="outlined"
              onClick={async () => {
                try {
                  onChange(await addLungSound(activeRole, p.id, lung));
                  setLung({ location: "RUL", finding: "clear", notes: "" });
                } catch (e) { setError((e as Error).message); }
              }}
            >
              Add finding
            </Button>
          </Stack>
        )}
      </Paper>
    </Box>
  );
}
