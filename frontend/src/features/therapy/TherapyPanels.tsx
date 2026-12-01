import { useState, type ReactNode } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, MenuItem, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow,
  TextField, Typography,
} from "@mui/material";
import type { GoalProgress, Patient, TherapyRecord, Visit } from "../../types";
import { addTherapyRecord, markTherapyEnteredInError, updateTherapyGoal, type TherapyRecordInput } from "../../api/chart";
import { useSession } from "../auth/useSession";
import { canEditSection } from "../chart/access";
import { formatDate, formatDateTime } from "../../utils/format";
import { utep } from "../../theme/tokens";
import {
  GOAL_PROGRESS, MEASURE_CATEGORIES, OUTCOME_UNITS, PROGNOSIS, TREATMENT_CATEGORIES, activeGoals, categoryLabel,
  currentPlan, liveRecords, previousValue, sideLabel, thisVisit, treatmentTotals,
} from "./therapy";

const card = { p: 2.5, borderRadius: "16px" } as const;
const titleSx = { color: utep.navy, fontSize: 18 } as const;

interface PanelProps {
  patient: Patient;
  visit?: Visit;
  onChange: (patient: Patient) => void;
  /** Extra condition from the caller (e.g. a closed visit); the section lock is checked here too. */
  canAct?: boolean;
}

function useTherapyEdit(p: Patient, canAct = true) {
  const { user, activeRole } = useSession();
  const editable = canAct && canEditSection(activeRole, p, "therapy", user.id);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (work: () => Promise<Patient>, onChange: (patient: Patient) => void) => {
    setBusy(true);
    setError("");
    try {
      onChange(await work());
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { activeRole, editable, error, setError, busy, run };
}

function Header({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap", mb: 1.5 }}>
      <Typography component="h3" variant="h6" sx={{ ...titleSx, flex: 1 }}>{title}</Typography>
      {children}
    </Box>
  );
}

/* ---------------------------------------------------------------- Tests and measures */

export function MeasuresPanel({ patient: p, visit, onChange, canAct }: PanelProps) {
  const { activeRole, editable, error, setError, busy, run } = useTherapyEdit(p, canAct);
  const empty = { category: "rom", label: "", side: "", value: "", unit: "deg", notes: "" };
  const [draft, setDraft] = useState(empty);
  const all = liveRecords(p).filter((row) => row.kind === "measure");
  const today = thisVisit(all, visit);
  const earlier = all.filter((row) => !today.includes(row));
  const category = MEASURE_CATEGORIES.find((c) => c.id === draft.category) ?? MEASURE_CATEGORIES[0];

  const save = async () => {
    const body: TherapyRecordInput = {
      kind: "measure", category: draft.category, label: draft.label.trim(), value: draft.value.trim(),
      unit: draft.unit.trim() || undefined, side: (draft.side || undefined) as TherapyRecord["side"],
      notes: draft.notes.trim() || undefined,
    };
    if (await run(() => addTherapyRecord(activeRole, p.id, body), onChange)) {
      setDraft({ ...empty, category: draft.category, unit: category.unit ?? "" });
    }
  };

  return (
    <Paper sx={card}>
      <Header title="Tests and measures">
        <Typography variant="body2" color="text.secondary">{today.length} this visit</Typography>
      </Header>
      {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 1.5 }}>{error}</Alert>}
      <MeasureTable rows={today} all={all} emptyText="Nothing measured this visit yet." editable={editable}
        onError={(id) => run(() => markTherapyEnteredInError(activeRole, p.id, id), onChange)} />
      {editable && (
        <Box role="group" aria-label="Record a measure" sx={{ mt: 2, display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr", lg: "180px 1.6fr 120px 1fr 90px" } }}>
          <TextField select size="small" label="Kind of measure" value={draft.category}
            onChange={(e) => {
              const next = MEASURE_CATEGORIES.find((c) => c.id === e.target.value)!;
              setDraft({ ...draft, category: next.id, label: "", unit: next.unit ?? "" });
            }}>
            {MEASURE_CATEGORIES.map((c) => <MenuItem key={c.id} value={c.id}>{c.label}</MenuItem>)}
          </TextField>
          <Autocomplete
            freeSolo options={category.presets} inputValue={draft.label}
            onInputChange={(_, value) => setDraft({ ...draft, label: value, unit: OUTCOME_UNITS[value] ?? draft.unit })}
            renderInput={(params) => <TextField {...params} size="small" label="Test or measure" />}
          />
          <TextField select size="small" label="Side" value={draft.side} onChange={(e) => setDraft({ ...draft, side: e.target.value })}>
            <MenuItem value="">Not sided</MenuItem>
            <MenuItem value="left">Left</MenuItem>
            <MenuItem value="right">Right</MenuItem>
            <MenuItem value="bilateral">Bilateral</MenuItem>
          </TextField>
          <TextField size="small" label="Result" placeholder={category.hint} value={draft.value} onChange={(e) => setDraft({ ...draft, value: e.target.value })} />
          <TextField size="small" label="Unit" value={draft.unit} onChange={(e) => setDraft({ ...draft, unit: e.target.value })} />
          <TextField size="small" label="Notes (optional)" value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })}
            sx={{ gridColumn: { lg: "1 / span 4" } }} placeholder="Pain with end range, compensations, test position" />
          <Button variant="contained" color="secondary" disabled={busy || !draft.label.trim() || !draft.value.trim()} onClick={save}>
            Record
          </Button>
        </Box>
      )}
      {earlier.length > 0 && (
        <Box sx={{ mt: 2.5 }}>
          <Typography variant="subtitle2" sx={{ mb: 0.75 }}>Earlier measures</Typography>
          <MeasureTable rows={earlier} all={all} emptyText="" editable={false} onError={() => undefined} />
        </Box>
      )}
    </Paper>
  );
}

function MeasureTable({ rows, all, emptyText, editable, onError }: {
  rows: TherapyRecord[]; all: TherapyRecord[]; emptyText: string; editable: boolean; onError: (id: string) => void;
}) {
  if (rows.length === 0) return emptyText ? <Typography variant="body2" color="text.secondary">{emptyText}</Typography> : null;
  return (
    <Table size="small" aria-label="Measures">
      <TableHead>
        <TableRow>
          <TableCell>Measure</TableCell>
          <TableCell>Result</TableCell>
          <TableCell>Last time</TableCell>
          <TableCell>Recorded</TableCell>
          {editable && <TableCell />}
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map((row) => {
          const before = previousValue(all, row);
          return (
            <TableRow key={row.id}>
              <TableCell>
                <Typography variant="body2" sx={{ fontWeight: 600 }}>{sideLabel(row.side) && `${sideLabel(row.side)} `}{row.label}</Typography>
                <Typography variant="caption" color="text.secondary">{categoryLabel(row.category)}{row.notes ? ` · ${row.notes}` : ""}</Typography>
              </TableCell>
              <TableCell sx={{ fontWeight: 700 }}>{row.value}{row.unit ? ` ${row.unit}` : ""}</TableCell>
              <TableCell>{before ? `${before.value}${before.unit ? ` ${before.unit}` : ""}` : "—"}</TableCell>
              <TableCell>{[row.recordedByName, row.recordedAt ? formatDateTime(row.recordedAt) : ""].filter(Boolean).join(" · ")}</TableCell>
              {editable && (
                <TableCell>
                  <Button size="small" color="error" onClick={() => row.id && onError(row.id)}>Entered in error</Button>
                </TableCell>
              )}
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

/* ---------------------------------------------------------------- Goals */

export function GoalsPanel({ patient: p, onChange, canAct }: PanelProps) {
  const { activeRole, editable, error, setError, busy, run } = useTherapyEdit(p, canAct);
  const empty = { term: "short" as "short" | "long", label: "", baseline: "", target: "", targetDate: "" };
  const [draft, setDraft] = useState(empty);
  const goals = liveRecords(p).filter((row) => row.kind === "goal");

  const add = async () => {
    const ok = await run(() => addTherapyRecord(activeRole, p.id, {
      kind: "goal", label: draft.label.trim(),
      details: { term: draft.term, baseline: draft.baseline.trim() || null, target: draft.target.trim() || null, targetDate: draft.targetDate || null },
    }), onChange);
    if (ok) setDraft(empty);
  };

  return (
    <Paper sx={card}>
      <Header title="Goals">
        <Typography variant="body2" color="text.secondary">{activeGoals(p).length} active</Typography>
      </Header>
      {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 1.5 }}>{error}</Alert>}
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
        Write each goal so it can be measured: who, does what, how well, by when. Short-term goals usually take 2 to 4 weeks; long-term goals cover the episode of care.
      </Typography>
      {goals.length === 0 ? (
        <Typography variant="body2" sx={{ mb: 1.5 }}>No goals yet.</Typography>
      ) : (
        <Stack spacing={1.25} sx={{ mb: 2 }}>
          {goals.map((goal) => (
            <Box key={goal.id} sx={{ p: 1.5, border: `1px solid ${utep.lineSoft}`, borderRadius: 1.5, display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
              <Chip size="small" label={goal.details.term === "long" ? "Long-term" : "Short-term"}
                sx={{ fontWeight: 700, bgcolor: goal.details.term === "long" ? "#E8EEF9" : utep.orangeSoft, color: utep.navy }} />
              <Box sx={{ flex: 1, minWidth: 220 }}>
                <Typography variant="body2" sx={{ fontWeight: 600 }}>{goal.label}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {[goal.details.baseline && `Baseline: ${goal.details.baseline}`, goal.details.target && `Target: ${goal.details.target}`,
                    goal.details.targetDate && `By ${formatDate(goal.details.targetDate)}`].filter(Boolean).join(" · ") || "No baseline or target recorded"}
                </Typography>
              </Box>
              <TextField
                select size="small" label="Progress" value={goal.details.progress ?? "not_started"} disabled={!editable || busy}
                onChange={(e) => goal.id && run(() => updateTherapyGoal(activeRole, p.id, goal.id!, { details: { progress: e.target.value as GoalProgress } }), onChange)}
                sx={{ minWidth: 150 }}
                slotProps={{ htmlInput: { "aria-label": `Progress on: ${goal.label}` } }}
              >
                {GOAL_PROGRESS.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
              </TextField>
            </Box>
          ))}
        </Stack>
      )}
      {editable && (
        <Box role="group" aria-label="Add a goal" sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", md: "150px 1fr" } }}>
          <TextField select size="small" label="Term" value={draft.term} onChange={(e) => setDraft({ ...draft, term: e.target.value as "short" | "long" })}>
            <MenuItem value="short">Short-term</MenuItem>
            <MenuItem value="long">Long-term</MenuItem>
          </TextField>
          <TextField size="small" label="Goal" value={draft.label} onChange={(e) => setDraft({ ...draft, label: e.target.value })}
            placeholder="Patient will ascend 12 stairs reciprocally with one rail, independently, in 4 weeks" />
          <TextField size="small" label="Baseline" value={draft.baseline} onChange={(e) => setDraft({ ...draft, baseline: e.target.value })} placeholder="Step-to pattern, 2 rails" />
          <Box sx={{ display: "flex", gap: 1.25, flexWrap: "wrap" }}>
            <TextField size="small" label="Target" value={draft.target} onChange={(e) => setDraft({ ...draft, target: e.target.value })} sx={{ flex: 1, minWidth: 160 }} />
            <TextField size="small" type="date" label="Target date" value={draft.targetDate} onChange={(e) => setDraft({ ...draft, targetDate: e.target.value })}
              slotProps={{ inputLabel: { shrink: true } }} />
            <Button variant="outlined" disabled={busy || !draft.label.trim()} onClick={add}>Add goal</Button>
          </Box>
        </Box>
      )}
    </Paper>
  );
}

/* ---------------------------------------------------------------- Plan of care */

export function PlanOfCarePanel({ patient: p, onChange, canAct }: PanelProps) {
  const { activeRole, editable, error, setError, busy, run } = useTherapyEdit(p, canAct);
  const plan = currentPlan(p);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ frequency: "", durationWeeks: "", prognosis: "Good", interventions: "" });

  const startEdit = () => {
    setDraft({
      frequency: plan?.details.frequency ?? "2x/week", durationWeeks: plan?.details.durationWeeks ? String(plan.details.durationWeeks) : "6",
      prognosis: plan?.details.prognosis ?? "Good", interventions: plan?.details.interventions ?? "",
    });
    setEditing(true);
  };

  const save = async () => {
    const ok = await run(() => addTherapyRecord(activeRole, p.id, {
      kind: "plan", label: "Plan of care",
      details: { frequency: draft.frequency.trim(), durationWeeks: draft.durationWeeks ? Number(draft.durationWeeks) : null, prognosis: draft.prognosis, interventions: draft.interventions.trim() },
    }), onChange);
    if (ok) setEditing(false);
  };

  return (
    <Paper sx={card}>
      <Header title="Plan of care">
        {editable && !editing && <Button variant="outlined" size="small" onClick={startEdit}>{plan ? "Revise plan" : "Write plan of care"}</Button>}
      </Header>
      {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 1.5 }}>{error}</Alert>}
      {!editing && (plan ? (
        <Stack spacing={0.5}>
          <Typography variant="body2"><strong>Frequency and duration:</strong> {plan.details.frequency || "—"}{plan.details.durationWeeks ? ` for ${plan.details.durationWeeks} weeks` : ""}</Typography>
          <Typography variant="body2"><strong>Prognosis:</strong> {plan.details.prognosis || "—"}</Typography>
          <Typography variant="body2"><strong>Planned interventions:</strong> {plan.details.interventions || "—"}</Typography>
          <Typography variant="caption" color="text.secondary">
            {[plan.recordedByName, plan.recordedAt ? formatDateTime(plan.recordedAt) : ""].filter(Boolean).join(" · ")}
          </Typography>
        </Stack>
      ) : (
        <Typography variant="body2" color="text.secondary">No plan of care yet. It sets how often you'll see the patient, for how long, and what you'll do.</Typography>
      ))}
      {editing && (
        <Box role="group" aria-label="Plan of care" sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr 1fr" } }}>
          <TextField size="small" label="Frequency" value={draft.frequency} onChange={(e) => setDraft({ ...draft, frequency: e.target.value })} placeholder="2x/week" />
          <TextField size="small" type="number" label="Duration (weeks)" value={draft.durationWeeks} onChange={(e) => setDraft({ ...draft, durationWeeks: e.target.value })} />
          <TextField select size="small" label="Prognosis" value={draft.prognosis} onChange={(e) => setDraft({ ...draft, prognosis: e.target.value })}>
            {PROGNOSIS.map((item) => <MenuItem key={item} value={item}>{item}</MenuItem>)}
          </TextField>
          <TextField size="small" multiline minRows={2} label="Planned interventions" value={draft.interventions}
            onChange={(e) => setDraft({ ...draft, interventions: e.target.value })} sx={{ gridColumn: { sm: "1 / span 3" } }}
            placeholder="Therapeutic exercise, manual therapy, gait training, home exercise program" />
          <Stack direction="row" spacing={1}>
            <Button variant="contained" color="secondary" disabled={busy || !draft.frequency.trim()} onClick={save}>Save plan of care</Button>
            <Button onClick={() => setEditing(false)}>Cancel</Button>
          </Stack>
        </Box>
      )}
    </Paper>
  );
}

/* ---------------------------------------------------------------- Treatment given */

export function TreatmentPanel({ patient: p, visit, onChange, canAct }: PanelProps) {
  const { activeRole, editable, error, setError, busy, run } = useTherapyEdit(p, canAct);
  const empty = { category: "therapeutic_exercise", label: "", minutes: "", timed: true, notes: "" };
  const [draft, setDraft] = useState(empty);
  const rows = thisVisit(liveRecords(p), visit).filter((row) => row.kind === "treatment");
  const totals = treatmentTotals(rows);

  const add = async () => {
    const ok = await run(() => addTherapyRecord(activeRole, p.id, {
      kind: "treatment", category: draft.category, label: draft.label.trim(), notes: draft.notes.trim() || undefined,
      details: { minutes: Number(draft.minutes) || 0, timed: draft.timed },
    }), onChange);
    if (ok) setDraft({ ...empty, category: draft.category });
  };

  return (
    <Paper sx={card}>
      <Header title="Treatment this visit">
        <Typography variant="body2" color="text.secondary" role="status">
          {totals.total} min total · {totals.timed} timed min · {totals.units} timed unit{totals.units === 1 ? "" : "s"}
        </Typography>
      </Header>
      {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 1.5 }}>{error}</Alert>}
      {rows.length === 0 ? (
        <Typography variant="body2" color="text.secondary">No treatment recorded this visit.</Typography>
      ) : (
        <Table size="small" aria-label="Treatment this visit">
          <TableHead>
            <TableRow>
              <TableCell>Intervention</TableCell>
              <TableCell>Minutes</TableCell>
              <TableCell>Details</TableCell>
              {editable && <TableCell />}
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.id}>
                <TableCell>
                  <Typography variant="body2" sx={{ fontWeight: 600 }}>{row.label}</Typography>
                  <Typography variant="caption" color="text.secondary">{categoryLabel(row.category)}</Typography>
                </TableCell>
                <TableCell>{row.details.minutes ?? 0}{row.details.timed === false ? " (untimed)" : ""}</TableCell>
                <TableCell>{row.notes || "—"}</TableCell>
                {editable && (
                  <TableCell>
                    <Button size="small" color="error" onClick={() => row.id && run(() => markTherapyEnteredInError(activeRole, p.id, row.id!), onChange)}>
                      Entered in error
                    </Button>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {editable && (
        <Box role="group" aria-label="Record treatment" sx={{ mt: 2, display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr", lg: "220px 1.5fr 110px 150px" } }}>
          <TextField select size="small" label="Intervention type" value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
            {TREATMENT_CATEGORIES.map((c) => <MenuItem key={c.id} value={c.id}>{c.label}</MenuItem>)}
          </TextField>
          <TextField size="small" label="What you did" value={draft.label} onChange={(e) => setDraft({ ...draft, label: e.target.value })}
            placeholder="Quad sets 3x10, SLR 3x10, mini squats 2x15" />
          <TextField size="small" type="number" label="Minutes" value={draft.minutes} onChange={(e) => setDraft({ ...draft, minutes: e.target.value })} />
          <TextField select size="small" label="Timed?" value={draft.timed ? "yes" : "no"} onChange={(e) => setDraft({ ...draft, timed: e.target.value === "yes" })}>
            <MenuItem value="yes">Timed</MenuItem>
            <MenuItem value="no">Untimed</MenuItem>
          </TextField>
          <TextField size="small" label="Parameters and response (optional)" value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })}
            sx={{ gridColumn: { lg: "1 / span 3" } }} placeholder="Cues needed, tolerance, pain response" />
          <Button variant="contained" color="secondary" disabled={busy || !draft.label.trim() || !draft.minutes} onClick={add}>Add treatment</Button>
        </Box>
      )}
      <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1.5 }}>
        Timed units follow the 8-minute rule: total timed minutes in 15-minute units, with a unit counted from 8 minutes left over.
      </Typography>
    </Paper>
  );
}

/** The whole flowsheet, for the chart's Rehab tab. */
export function TherapyFlowsheet({ patient, visit, onChange }: PanelProps) {
  return (
    <Stack spacing={2.5}>
      <MeasuresPanel patient={patient} visit={visit} onChange={onChange} />
      <GoalsPanel patient={patient} onChange={onChange} />
      <PlanOfCarePanel patient={patient} onChange={onChange} />
      <TreatmentPanel patient={patient} visit={visit} onChange={onChange} />
    </Stack>
  );
}
