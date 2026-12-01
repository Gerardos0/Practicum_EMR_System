import { useState } from "react";
import {
  Alert, Box, Button, IconButton, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Tooltip, Typography,
} from "@mui/material";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutlined";
import type { GradingCriterion } from "../../../types";

type Row = { id?: string; label: string; detail: string; points: string };

function toRows(criteria: GradingCriterion[]): Row[] {
  return criteria.map((item) => ({
    id: item.id,
    label: item.label,
    detail: item.detail ?? "",
    points: item.max_points == null ? "" : String(item.max_points),
  }));
}

/**
 * Lets an instructor check and fix the criteria parsed from an uploaded rubric, or type one in.
 * Small line items (1–2 points each) are fine; students see where every point comes from.
 */
export default function RubricCriteriaEditor({
  criteria, onSave, onCancel,
}: {
  criteria: GradingCriterion[];
  onSave: (criteria: { id?: string; label: string; detail: string; max_points: number | null }[]) => Promise<void>;
  onCancel: () => void;
}) {
  const [rows, setRows] = useState<Row[]>(criteria.length ? toRows(criteria) : [{ label: "", detail: "", points: "" }]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const total = rows.reduce((sum, row) => sum + (Number.parseInt(row.points, 10) || 0), 0);

  const update = (index: number, patch: Partial<Row>) =>
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...patch } : row)));

  return (
    <Box sx={{ mt: 1.5 }}>
      <Table size="small" aria-label="Rubric criteria">
        <TableHead>
          <TableRow>
            <TableCell>Criterion</TableCell>
            <TableCell>What earns the points</TableCell>
            <TableCell sx={{ width: 96 }}>Points</TableCell>
            <TableCell sx={{ width: 48 }} />
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((row, index) => (
            <TableRow key={row.id ?? `new-${index}`}>
              <TableCell>
                <TextField
                  size="small" fullWidth value={row.label} placeholder="Chief complaint"
                  slotProps={{ htmlInput: { "aria-label": `Criterion ${index + 1} name`, maxLength: 120 } }}
                  onChange={(e) => update(index, { label: e.target.value })}
                />
              </TableCell>
              <TableCell>
                <TextField
                  size="small" fullWidth multiline value={row.detail} placeholder="Stated in the patient's words"
                  slotProps={{ htmlInput: { "aria-label": `Criterion ${index + 1} description` } }}
                  onChange={(e) => update(index, { detail: e.target.value })}
                />
              </TableCell>
              <TableCell>
                <TextField
                  size="small" value={row.points} inputMode="numeric"
                  slotProps={{ htmlInput: { "aria-label": `Criterion ${index + 1} points`, pattern: "[0-9]*" } }}
                  onChange={(e) => update(index, { points: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) })}
                />
              </TableCell>
              <TableCell>
                <Tooltip title="Remove criterion">
                  <IconButton
                    aria-label={`Remove criterion ${index + 1}`}
                    onClick={() => setRows((current) => current.filter((_, i) => i !== index))}
                  >
                    <DeleteOutlineIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <Stack direction="row" spacing={1.5} sx={{ mt: 1.5, alignItems: "center", flexWrap: "wrap" }}>
        <Button onClick={() => setRows((current) => [...current, { label: "", detail: "", points: "" }])}>Add criterion</Button>
        <Typography variant="body2" color="text.secondary" sx={{ flexGrow: 1 }}>Total: {total} points</Typography>
        <Button onClick={onCancel} disabled={busy}>Cancel</Button>
        <Button
          variant="contained"
          disabled={busy || !rows.some((row) => row.label.trim())}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              await onSave(rows
                .filter((row) => row.label.trim())
                .map((row) => ({
                  id: row.id,
                  label: row.label.trim(),
                  detail: row.detail.trim(),
                  max_points: row.points === "" ? null : Number.parseInt(row.points, 10),
                })));
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          Save criteria
        </Button>
      </Stack>
      {error && <Alert severity="error" sx={{ mt: 1.5 }}>{error}</Alert>}
    </Box>
  );
}
