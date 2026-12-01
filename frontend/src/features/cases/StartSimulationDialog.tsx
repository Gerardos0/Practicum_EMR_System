import { useState } from "react";
import { Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField, Typography } from "@mui/material";
import type { AuthoredCase, Patient, User } from "../../types";
import { startSimulation } from "../../api/cases";
import { listRoster } from "../../api/roster";
import { useSession } from "../auth/useSession";
import { SimulationBadge } from "../../components/SimulationMode";
import { simulation } from "../../theme/tokens";
import { useAsync } from "../../utils/useAsync";

interface Props {
  item: AuthoredCase;
  onClose: () => void;
  onStarted: (patient: Patient) => void;
}

export default function StartSimulationDialog({ item, onClose, onStarted }: Props) {
  const { activeRole, courseId } = useSession();
  const roster = useAsync(() => listRoster(courseId), [courseId]);
  const students = (roster.data ?? []).filter((student) => student.rosterStatus !== "inactive");
  const [nurseId, setNurseId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    if (!nurseId) {
      setError("Choose the student who will be the nurse.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const chart = await startSimulation(activeRole, courseId, item.id, { nurseId });
      onStarted(chart);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  const field = (label: string, value: string, set: (next: string) => void, required = false) => (
    <TextField select label={label} value={value} required={required} onChange={(event) => set(event.target.value)} disabled={roster.loading}>
      <MenuItem value="">{required ? "Choose a student" : "None"}</MenuItem>
      {students.map((student: User) => (
        <MenuItem key={student.id} value={student.id}>{student.fullName}</MenuItem>
      ))}
    </TextField>
  );

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle sx={{ borderTop: `4px solid ${simulation.red}` }}>
        Start simulation
        <SimulationBadge label="Simulation mode" sx={{ ml: 1, verticalAlign: "middle" }} />
      </DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          One shared chart for {item.lastName}, {item.firstName}. Pick the student who is the nurse —
          they open Live simulations and record vitals, then write the visit note. Graded copies stay private.
        </Typography>
        <Stack spacing={2}>
          {error && <Alert severity="error">{error}</Alert>}
          {field("Nurse", nurseId, setNurseId, true)}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" disabled={busy} onClick={submit}>{busy ? "Starting..." : "Start"}</Button>
      </DialogActions>
    </Dialog>
  );
}
