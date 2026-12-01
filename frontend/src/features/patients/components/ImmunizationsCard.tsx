import { useState } from "react";
import { Alert, Button, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import type { Patient } from "../../../types";
import { addImmunization, markImmunizationEnteredInError } from "../../../api/chart";
import { useSession } from "../../auth/useSession";
import { canEditSection } from "../../chart/access";
import { formatDate } from "../../../utils/format";

const blank = { vaccine: "", administeredOn: "", dose: "", notes: "" };

/** Immunization history (FR-17). Entries are corrected with "entered in error", never deleted. */
export default function ImmunizationsCard({
  patient, onChange, cardSx, titleSx,
}: {
  patient: Patient;
  onChange: (next: Patient) => void;
  cardSx?: object;
  titleSx?: object;
}) {
  const { user, activeRole } = useSession();
  const [form, setForm] = useState(blank);
  const [error, setError] = useState("");
  const editable = canEditSection(activeRole, patient, "immunizations", user.id);
  const rows = (patient.immunizations ?? [])
    .filter((row) => (row.status ?? "recorded") === "recorded")
    .sort((a, b) => (b.administeredOn ?? "").localeCompare(a.administeredOn ?? ""));

  return (
    <Paper sx={cardSx}>
      <Typography component="h2" variant="h6" sx={titleSx}>Immunizations</Typography>
      {error && <Alert severity="error" sx={{ mb: 1.5 }} onClose={() => setError("")}>{error}</Alert>}
      {rows.length === 0 ? (
        <Typography variant="body2" color="text.secondary">None documented</Typography>
      ) : (
        <Table size="small" aria-label="Immunizations">
          <TableHead>
            <TableRow>
              <TableCell>Vaccine</TableCell>
              <TableCell>Date given</TableCell>
              <TableCell>Dose / series</TableCell>
              <TableCell>Notes</TableCell>
              {editable && <TableCell />}
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.id ?? `${row.vaccine}-${row.administeredOn}`}>
                <TableCell>{row.vaccine}</TableCell>
                <TableCell>{row.administeredOn ? formatDate(row.administeredOn) : "Date unknown"}</TableCell>
                <TableCell>{row.dose || "—"}</TableCell>
                <TableCell>{row.notes || "—"}</TableCell>
                {editable && row.id && (
                  <TableCell>
                    <Button
                      size="small"
                      color="error"
                      onClick={async () => {
                        try { onChange(await markImmunizationEnteredInError(activeRole, patient.id, row.id!)); }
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
      {editable && (
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mt: 1.5, alignItems: "flex-start" }}>
          <TextField size="small" label="Vaccine" value={form.vaccine} onChange={(e) => setForm({ ...form, vaccine: e.target.value })} sx={{ minWidth: 180 }} />
          <TextField
            size="small" label="Date given" type="date" value={form.administeredOn}
            onChange={(e) => setForm({ ...form, administeredOn: e.target.value })}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <TextField size="small" label="Dose / series" value={form.dose} onChange={(e) => setForm({ ...form, dose: e.target.value })} />
          <TextField size="small" label="Notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} sx={{ flex: 1, minWidth: 140 }} />
          <Button
            variant="outlined"
            disabled={!form.vaccine.trim()}
            onClick={async () => {
              try {
                onChange(await addImmunization(activeRole, patient.id, {
                  vaccine: form.vaccine.trim(),
                  administeredOn: form.administeredOn || undefined,
                  dose: form.dose.trim() || undefined,
                  notes: form.notes.trim() || undefined,
                }));
                setForm(blank);
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            Add
          </Button>
        </Stack>
      )}
    </Paper>
  );
}
