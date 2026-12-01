import { useState } from "react";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Paper, Stack, TextField, Typography,
} from "@mui/material";
import type { Appointment, Patient, Referral } from "../../types";
import { bookAppointment, createReferral, listAppointments, listReferrals, updateAppointment } from "../../api/scheduling";
import { useSession } from "../auth/useSession";
import { can } from "../../utils/permissions";
import { canChartPatient } from "../chart/access";
import { disciplineLabel } from "../../utils/labels";
import { formatDate, formatDateTime } from "../../utils/format";
import { useAsync } from "../../utils/useAsync";
import ReferralDialog from "./ReferralDialog";
import ReferralStatusChip from "./ReferralStatusChip";

const APPOINTMENT_LABEL: Record<string, string> = {
  scheduled: "Scheduled",
  completed: "Completed",
  cancelled: "Cancelled",
  no_show: "No-show",
};

function canBook(role: string, patient: Patient, userId: string): boolean {
  if (can(role as never, "patient:update_status") || can(role as never, "case:author")) return true;
  if (role !== "student" || patient.mode === "case") return false;
  return canChartPatient("student", patient, userId);
}

export default function SchedulingTab({ patient, section = "both" }: { patient: Patient; section?: "appointments" | "referrals" | "both" }) {
  const { user, activeRole } = useSession();
  const chartable = canChartPatient(activeRole, patient, user.id);
  const bookable = canBook(activeRole, patient, user.id);
  const [open, setOpen] = useState(false);
  const [booking, setBooking] = useState(false);
  const [error, setError] = useState("");
  const appts = useAsync(() => listAppointments(patient.id, activeRole), [patient.id, activeRole]);
  const refs = useAsync(() => listReferrals(patient.id, activeRole), [patient.id, activeRole]);

  const all = appts.data ?? [];
  const upcoming = all.filter((a) => (a.status ?? "scheduled") === "scheduled");
  const past = all.filter((a) => (a.status ?? "scheduled") !== "scheduled");

  return (
    <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: section === "both" ? { md: "1fr 1fr" } : "1fr" }}>
      {(section === "both" || section === "appointments") && <Paper sx={{ p: 2.5, borderRadius: "16px" }}>
        <Box sx={{ display: "flex", alignItems: "center", mb: 1.5 }}>
          <Typography component="h2" variant="h6" sx={{ flex: 1 }}>Upcoming appointments</Typography>
          {bookable && <Button variant="outlined" onClick={() => setBooking(true)}>Book appointment</Button>}
        </Box>
        {error && <Alert severity="error" sx={{ mb: 1.5 }} onClose={() => setError("")}>{error}</Alert>}
        {upcoming.length === 0 && <Typography variant="body2" color="text.secondary">None scheduled.</Typography>}
        <Stack spacing={1.5}>
          {upcoming.map((a) => (
            <AppointmentRow
              key={a.id}
              item={a}
              onCancel={bookable ? async () => {
                setError("");
                try {
                  await updateAppointment(activeRole, a.id, { status: "cancelled" });
                  appts.reload();
                } catch (e) {
                  setError((e as Error).message);
                }
              } : undefined}
            />
          ))}
        </Stack>
        {past.length > 0 && (
          <>
            <Typography variant="subtitle2" sx={{ mt: 2.5, mb: 1 }}>Past and cancelled</Typography>
            <Stack spacing={1}>
              {past.map((a) => <AppointmentRow key={a.id} item={a} />)}
            </Stack>
          </>
        )}
      </Paper>}

      {(section === "both" || section === "referrals") && <Paper sx={{ p: 2.5, borderRadius: "16px" }}>
        <Box sx={{ display: "flex", alignItems: "center", mb: 1.5 }}>
          <Typography component="h2" variant="h6" sx={{ flex: 1 }}>Referrals</Typography>
          {can(activeRole, "referral:create") && chartable && <Button variant="outlined" onClick={() => setOpen(true)}>Create referral</Button>}
        </Box>
        {(refs.data ?? []).length === 0 && <Typography variant="body2" color="text.secondary">No referrals yet.</Typography>}
        <Stack spacing={1.5}>
          {refs.data?.map((r: Referral) => (
            <Box key={r.id}>
              <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
                <Typography variant="body2" sx={{ fontWeight: 700 }}>To {disciplineLabel[r.toDiscipline]}</Typography>
                {r.urgency === "urgent" && <Chip size="small" color="error" label="Urgent" />}
                <ReferralStatusChip status={r.status} />
              </Box>
              <Typography variant="body2">{r.reason}</Typography>
              <Typography variant="caption" color="text.secondary">{r.createdByName}, {formatDate(r.createdAt)}</Typography>
              {r.respondedByName && (
                <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                  {r.respondedByName}{r.responseNote ? `: ${r.responseNote}` : ""}
                </Typography>
              )}
            </Box>
          ))}
        </Stack>
      </Paper>}

      <ReferralDialog
        open={open}
        onClose={() => setOpen(false)}
        onCreate={async (input) => {
          await createReferral(activeRole, { ...input, patientId: patient.id });
          refs.reload();
        }}
      />
      <BookAppointmentDialog
        open={booking}
        onClose={() => setBooking(false)}
        onBook={async (input) => {
          await bookAppointment(activeRole, patient.id, input);
          appts.reload();
        }}
      />
    </Box>
  );
}

function AppointmentRow({ item, onCancel }: { item: Appointment; onCancel?: () => void }) {
  const status = item.status ?? "scheduled";
  return (
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-start" }}>
      <Box sx={{ flex: 1 }}>
        <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>
          <Typography variant="body2" sx={{ fontWeight: 700, textDecoration: status === "cancelled" ? "line-through" : undefined }}>
            {formatDateTime(item.when)}
          </Typography>
          {status !== "scheduled" && <Chip size="small" variant="outlined" label={APPOINTMENT_LABEL[status] ?? status} />}
        </Box>
        <Typography variant="body2">{item.kind}, {item.withWhom}</Typography>
        {item.notes && <Typography variant="caption" color="text.secondary">{item.notes}</Typography>}
      </Box>
      {onCancel && <Button size="small" onClick={onCancel}>Cancel</Button>}
    </Box>
  );
}

function BookAppointmentDialog({
  open, onClose, onBook,
}: {
  open: boolean;
  onClose: () => void;
  onBook: (input: { when: string; kind: string; withWhom: string; notes?: string }) => Promise<void>;
}) {
  const [when, setWhen] = useState("");
  const [kind, setKind] = useState("Follow-up visit");
  const [withWhom, setWithWhom] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ready = when && kind.trim() && withWhom.trim();

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>Book appointment</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          <TextField
            label="Date and time" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)}
            slotProps={{ inputLabel: { shrink: true } }} required
          />
          <TextField label="Visit type" value={kind} onChange={(e) => setKind(e.target.value)} required />
          <TextField label="With" placeholder="Clinic or provider" value={withWhom} onChange={(e) => setWithWhom(e.target.value)} required />
          <TextField label="Notes" multiline minRows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
          {error && <Alert severity="error">{error}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Close</Button>
        <Button
          variant="contained"
          disabled={!ready || busy}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              await onBook({ when: new Date(when).toISOString(), kind: kind.trim(), withWhom: withWhom.trim(), notes: notes.trim() || undefined });
              setWhen("");
              setWithWhom("");
              setNotes("");
              onClose();
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          Book
        </Button>
      </DialogActions>
    </Dialog>
  );
}
