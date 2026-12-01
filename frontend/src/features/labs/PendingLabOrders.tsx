import { useState } from "react";
import {
  Alert, Box, Button, Checkbox, Chip, FormControlLabel, MenuItem, Paper, Stack, TextField, Typography,
} from "@mui/material";
import type { Patient } from "../../types";
import { listClinicalOrders, resultLabOrder, type ClinicalOrderRecord } from "../../api/chart";
import { getPatient } from "../../api/patients";
import { useSession } from "../auth/useSession";
import { useAsync } from "../../utils/useAsync";
import { formatDateTime } from "../../utils/format";

const today = () => new Date().toISOString().slice(0, 10);

/**
 * Lab orders still waiting on a result (FR-29). Entering a result files it under Lab results,
 * linked to the order, and marks the order resulted. Panels (BMP, CBC) take one entry per analyte.
 */
export default function PendingLabOrders({
  patient, editable, onChange,
}: {
  patient: Patient;
  editable: boolean;
  onChange: (patient: Patient) => void;
}) {
  const { activeRole } = useSession();
  const orders = useAsync(() => listClinicalOrders(activeRole, patient.id), [activeRole, patient.id]);
  const pending = (orders.data ?? []).filter((row) => row.kind === "lab" && row.status === "ordered");
  if (orders.error || pending.length === 0) return null;

  return (
    <Paper sx={{ p: 2, borderRadius: "16px" }}>
      <Typography component="h2" variant="h6">Pending lab orders</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
        Ordered tests waiting on a result. {editable ? "Enter each result as it comes back." : ""}
      </Typography>
      <Stack spacing={1.5}>
        {pending.map((order) => (
          <PendingOrder
            key={order.id}
            order={order}
            editable={editable}
            onResult={async (body) => {
              await resultLabOrder(activeRole, patient.id, order.id, body);
              orders.reload();
              onChange(await getPatient(activeRole, patient.id));
            }}
          />
        ))}
      </Stack>
    </Paper>
  );
}

function PendingOrder({
  order, editable, onResult,
}: {
  order: ClinicalOrderRecord;
  editable: boolean;
  onResult: (body: Parameters<typeof resultLabOrder>[3]) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ name: order.name, value: "", unit: "", referenceRange: "", flag: "", collectedAt: today(), more: false });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Typography variant="subtitle2">{order.name}</Typography>
        {order.priority === "stat" && <Chip size="small" color="error" label="STAT" />}
        <Typography variant="caption" color="text.secondary" sx={{ flex: 1 }}>
          {order.specimen ? `${order.specimen} · ` : ""}{order.orderedByName}, {formatDateTime(order.orderedAt)}
        </Typography>
        {editable && !open && <Button size="small" variant="outlined" onClick={() => setOpen(true)}>Enter result</Button>}
      </Box>
      {open && (
        <Box role="group" aria-label={`Result for ${order.name}`} sx={{ mt: 1.5 }}>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "repeat(3, 1fr)" } }}>
            <TextField size="small" label="Test or analyte" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <TextField size="small" label="Result" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} required />
            <TextField size="small" label="Unit" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} />
            <TextField size="small" label="Reference range" value={form.referenceRange} onChange={(e) => setForm({ ...form, referenceRange: e.target.value })} />
            <TextField size="small" select label="Flag" value={form.flag} onChange={(e) => setForm({ ...form, flag: e.target.value })}>
              <MenuItem value="">Normal</MenuItem>
              <MenuItem value="H">High</MenuItem>
              <MenuItem value="L">Low</MenuItem>
            </TextField>
            <TextField
              size="small" type="date" label="Collected" value={form.collectedAt}
              slotProps={{ inputLabel: { shrink: true } }}
              onChange={(e) => setForm({ ...form, collectedAt: e.target.value })}
            />
          </Box>
          <FormControlLabel
            sx={{ mt: 0.5 }}
            control={<Checkbox checked={form.more} onChange={(e) => setForm({ ...form, more: e.target.checked })} />}
            label="More results to come on this order (for example, other values in a panel)"
          />
          {error && <Alert severity="error" sx={{ mb: 1 }}>{error}</Alert>}
          <Stack direction="row" spacing={1}>
            <Button
              variant="contained"
              size="small"
              disabled={busy || !form.value.trim() || !form.collectedAt}
              onClick={async () => {
                setBusy(true);
                setError("");
                try {
                  await onResult({
                    name: form.name.trim() || undefined,
                    value: form.value.trim(),
                    unit: form.unit.trim() || undefined,
                    referenceRange: form.referenceRange.trim() || undefined,
                    flag: (form.flag || undefined) as "H" | "L" | undefined,
                    collectedAt: form.collectedAt,
                    final: !form.more,
                  });
                  setForm({ ...form, name: order.name, value: "", unit: "", referenceRange: "", flag: "" });
                  if (!form.more) setOpen(false);
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              Save result
            </Button>
            <Button size="small" onClick={() => setOpen(false)}>Close</Button>
          </Stack>
        </Box>
      )}
    </Box>
  );
}
