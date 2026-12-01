import { useEffect, useState } from "react";
import {
  Alert, Box, Button, LinearProgress, Paper, ToggleButton, ToggleButtonGroup, Typography,
} from "@mui/material";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { listReviewQueue, type ReviewScope } from "../../api/notes";
import { useSession } from "../auth/useSession";
import { formatDateTime } from "../../utils/format";
import { useAsync } from "../../utils/useAsync";
import NoteStatusChip from "../../components/NoteStatusChip";
import EmptyState from "../../components/EmptyState";
import PageError from "../../components/PageError";
import { usePageHeading } from "../../components/usePageHeading";
import CountTabs from "../../components/CountTabs";
import CensusRow from "../../components/CensusRow";
import { nameInitials } from "../../components/census";
import { templateName } from "./noteTemplates";
import type { NoteStatus } from "../../types";
import type { WorkScope } from "../patients/boardLists";
import { isSimulationNote } from "../simulation/scope";
import { simulation } from "../../theme/tokens";

const FILTERS: { id: NoteStatus | "all"; label: string }[] = [
  { id: "pending_review", label: "Needs review" },
  { id: "returned", label: "Returned" },
  { id: "cosigned", label: "Co-signed" },
  { id: "all", label: "All" },
];

const QUEUE_STATUSES = new Set<NoteStatus>(["pending_review", "returned", "cosigned"]);

function tabFromSearch(value: string | null): NoteStatus | "all" {
  if (value === "all" || value === "returned" || value === "cosigned" || value === "pending_review") return value;
  return "pending_review";
}

interface Props {
  /** Class notes (the default) or simulation notes on the Simulation page. */
  scope?: WorkScope;
}

export default function ReviewQueuePage({ scope = "class" }: Props) {
  usePageHeading(scope === "simulation" ? null : "Review queue");
  const navigate = useNavigate();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const { activeRole, courseId } = useSession();
  const incoming = (location.state as { flash?: string } | null)?.flash ?? "";
  const [flash, setFlash] = useState("");
  const [seenFlash, setSeenFlash] = useState("");
  if (incoming && incoming !== seenFlash) {
    setSeenFlash(incoming);
    setFlash(incoming);
  }
  const filter = tabFromSearch(params.get("status"));
  // Whose notes: routed to me, or every assessment note in the course (Phase 1). Separate from the
  // class/simulation split, which decides which page the note belongs on.
  const routing: ReviewScope = params.get("scope") === "mine" ? "mine" : "all";
  const queue = useAsync(() => listReviewQueue(courseId, activeRole, routing), [courseId, activeRole, routing]);

  useEffect(() => {
    if (!incoming) return;
    navigate(".", { replace: true, state: null });
  }, [incoming, navigate]);

  const rows = (queue.data ?? [])
    .filter((q) => QUEUE_STATUSES.has(q.note.status))
    .filter((q) => isSimulationNote(q) === (scope === "simulation"));
  const items = rows.filter((q) => filter === "all" || q.note.status === filter);
  const count = (s: NoteStatus | "all") =>
    s === "all" ? rows.length : rows.filter((q) => q.note.status === s).length;

  if (queue.error) return <PageError error={queue.error} />;

  return (
    <Box>
      <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 1.5, mb: 2 }}>
        <Typography variant="body2" color="text.secondary">
          {scope === "simulation"
            ? "Notes students wrote during a simulation. Class assignments are in the Review queue."
            : routing === "mine"
              ? "Assessment notes routed to you. Simulation notes are on the Simulation page."
              : "Every assessment note in this course, whichever instructor it was routed to."}
          {" "}Students see their scores and your comments on My grades once you co-sign.
        </Typography>
        {scope !== "simulation" && (
          <ToggleButtonGroup
            size="small"
            exclusive
            value={routing}
            aria-label="Which notes to show"
            sx={{ "& .MuiToggleButton-root": { color: "text.primary" }, "& .MuiToggleButton-root.Mui-selected": { fontWeight: 700 } }}
            onChange={(_, value: ReviewScope | null) => {
              if (!value) return;
              const next = new URLSearchParams(params);
              if (value === "mine") next.set("scope", "mine");
              else next.delete("scope");
              setParams(next, { replace: true });
            }}
          >
            <ToggleButton value="all">All course notes</ToggleButton>
            <ToggleButton value="mine">Routed to me</ToggleButton>
          </ToggleButtonGroup>
        )}
      </Box>

      {flash && (
        <Alert severity="success" onClose={() => setFlash("")} sx={{ mb: 2 }}>{flash}</Alert>
      )}

      <Paper sx={{ overflow: "hidden", borderRadius: "16px", ...(scope === "simulation" && { border: `2px solid ${simulation.red}` }) }}>
        <CountTabs
          ariaLabel={scope === "simulation" ? "Simulation note status" : "Review status"}
          idPrefix="review-tab"
          panelId="review-panel"
          value={filter}
          onChange={(id) => {
            const next = new URLSearchParams(params);
            next.set("status", id);
            setParams(next, { replace: true });
          }}
          tabs={FILTERS.map((item) => ({ id: item.id, label: item.label, count: count(item.id) }))}
        />
        <Box role="tabpanel" id="review-panel" aria-labelledby={`review-tab-${filter}`} sx={{ bgcolor: "#fff" }}>
          {queue.loading && !queue.data ? <LinearProgress aria-label="Loading review queue" /> : items.length === 0 ? (
            <Box sx={{ px: 2, py: 2.5 }}>
              <EmptyState title={filter === "pending_review" ? "You're caught up" : "Nothing here"}>
                {filter === "pending_review"
                  ? "New submissions appear here as students sign their notes."
                  : "Try another tab to see returned or co-signed notes."}
              </EmptyState>
            </Box>
          ) : (
            <Box component="ul" aria-label="Notes" sx={{ listStyle: "none", m: 0, p: 0, containerType: "inline-size" }}>
              {items.map(({ note, patient }) => {
                const open = () => navigate(`/review/${note.id}`);
                return (
                  <CensusRow
                    key={note.id}
                    initials={nameInitials(`${patient.firstName} ${patient.lastName}`)}
                    title={`${patient.lastName}, ${patient.firstName}`}
                    meta={`Student: ${note.authorName}`}
                    primary={templateName(note.templateId)}
                    secondary={note.signedAt ? formatDateTime(note.signedAt) : "Not signed"}
                    onOpen={open}
                    simulation={note.mode === "simulation" || patient.mode === "simulation"}
                    ariaLabel={`Review note by ${note.authorName} on ${patient.lastName}, ${patient.firstName}`}
                    note={<NoteStatusChip status={note.status} />}
                    actions={(
                      <Button
                        size="small"
                        variant={note.status === "pending_review" ? "contained" : "outlined"}
                        color={note.status === "pending_review" ? "secondary" : "primary"}
                        onClick={open}
                      >
                        {note.status === "pending_review" ? "Review" : "Open"}
                      </Button>
                    )}
                  />
                );
              })}
            </Box>
          )}
        </Box>
      </Paper>
    </Box>
  );
}
