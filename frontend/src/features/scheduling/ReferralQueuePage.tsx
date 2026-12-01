import { useState } from "react";
import {
  Alert, Box, Button, Chip, LinearProgress, Paper, Stack, TextField, Typography,
} from "@mui/material";
import { useNavigate } from "react-router-dom";
import { listReferralQueue, respondToReferral } from "../../api/scheduling";
import { useSession } from "../auth/useSession";
import { can } from "../../utils/permissions";
import { disciplineLabel } from "../../utils/labels";
import { formatDate } from "../../utils/format";
import { useAsync } from "../../utils/useAsync";
import { usePageHeading } from "../../components/usePageHeading";
import EmptyState from "../../components/EmptyState";
import PageError from "../../components/PageError";
import CountTabs from "../../components/CountTabs";
import ReferralStatusChip from "./ReferralStatusChip";
import type { Referral, ReferralStatus } from "../../types";

const TABS: { id: "open" | "closed" | "all"; label: string }[] = [
  { id: "open", label: "Open" },
  { id: "closed", label: "Closed" },
  { id: "all", label: "All" },
];
const OPEN = new Set<ReferralStatus>(["sent", "accepted", "scheduled"]);

export default function ReferralQueuePage() {
  usePageHeading("Referrals");
  const navigate = useNavigate();
  const { activeRole, courseId, discipline, user } = useSession();
  const staff = can(activeRole, "note:cosign");
  const [tab, setTab] = useState<"open" | "closed" | "all">("open");
  const [error, setError] = useState("");
  const queue = useAsync(() => listReferralQueue(courseId, activeRole), [courseId, activeRole]);

  if (queue.error) return <PageError error={queue.error} />;
  const rows = queue.data ?? [];
  const isOpen = (r: Referral) => OPEN.has(r.status ?? "sent");
  const shown = rows.filter((r) => tab === "all" || (tab === "open" ? isOpen(r) : !isOpen(r)));
  const count = (id: "open" | "closed" | "all") =>
    id === "all" ? rows.length : rows.filter((r) => (id === "open" ? isOpen(r) : !isOpen(r))).length;

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {staff
          ? "Every referral written in this course, with where it stands."
          : `Referrals sent to ${discipline ? disciplineLabel[discipline] : "your discipline"} on charts you can open.`}
      </Typography>
      {error && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError("")}>{error}</Alert>}
      <Paper sx={{ overflow: "hidden", borderRadius: "16px" }}>
        <CountTabs
          ariaLabel="Referral status"
          idPrefix="referral-tab"
          panelId="referral-panel"
          value={tab}
          onChange={(id) => setTab(id as "open" | "closed" | "all")}
          tabs={TABS.map((item) => ({ id: item.id, label: item.label, count: count(item.id) }))}
        />
        <Box role="tabpanel" id="referral-panel" sx={{ bgcolor: "#fff", p: 2 }}>
          {queue.loading && !queue.data ? <LinearProgress aria-label="Loading referrals" /> : shown.length === 0 ? (
            <EmptyState title={tab === "open" ? "No open referrals" : "Nothing here"}>
              Referrals appear here when someone sends one to {staff ? "a discipline in this course" : "your discipline"}.
            </EmptyState>
          ) : (
            <Stack spacing={2} component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
              {shown.map((r) => (
                <ReferralItem
                  key={r.id}
                  item={r}
                  canRespond={staff || (r.toDiscipline === discipline && r.createdByName !== user.fullName)}
                  onOpen={() => navigate(`/patients/${r.patientId}?tab=referrals`)}
                  onRespond={async (status, note) => {
                    setError("");
                    try {
                      await respondToReferral(activeRole, r.id, status, note);
                      queue.reload();
                    } catch (e) {
                      setError((e as Error).message);
                    }
                  }}
                />
              ))}
            </Stack>
          )}
        </Box>
      </Paper>
    </Box>
  );
}

function ReferralItem({
  item, canRespond, onOpen, onRespond,
}: {
  item: Referral;
  canRespond: boolean;
  onOpen: () => void;
  onRespond: (status: Exclude<ReferralStatus, "sent">, note?: string) => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const status = item.status ?? "sent";
  const next: { status: Exclude<ReferralStatus, "sent">; label: string }[] =
    status === "sent" ? [{ status: "accepted", label: "Accept" }, { status: "declined", label: "Decline" }]
      : status === "accepted" ? [{ status: "scheduled", label: "Mark scheduled" }, { status: "completed", label: "Mark completed" }]
        : status === "scheduled" ? [{ status: "completed", label: "Mark completed" }]
          : [];

  return (
    <Box component="li" sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.75 }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Typography variant="subtitle2">{item.patientName ?? "Patient"}</Typography>
        {item.patientMrn && <Typography variant="caption" color="text.secondary">{item.patientMrn}</Typography>}
        <Typography variant="body2">to {disciplineLabel[item.toDiscipline]}</Typography>
        {item.urgency === "urgent" && <Chip size="small" color="error" label="Urgent" />}
        <ReferralStatusChip status={status} />
      </Box>
      <Typography variant="body2" sx={{ mt: 0.5 }}>{item.reason}</Typography>
      <Typography variant="caption" color="text.secondary">
        From {item.createdByName}, {formatDate(item.createdAt)}
        {item.respondedByName ? ` · ${item.respondedByName}${item.responseNote ? `: ${item.responseNote}` : ""}` : ""}
      </Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mt: 1.25, alignItems: { sm: "center" } }}>
        <Button size="small" onClick={onOpen}>Open chart</Button>
        {canRespond && next.length > 0 && (
          <>
            <TextField size="small" placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} sx={{ flex: 1 }} />
            {next.map((option) => (
              <Button
                key={option.status}
                size="small"
                variant={option.status === "declined" ? "text" : "outlined"}
                onClick={async () => { await onRespond(option.status, note.trim() || undefined); setNote(""); }}
              >
                {option.label}
              </Button>
            ))}
          </>
        )}
      </Stack>
    </Box>
  );
}
