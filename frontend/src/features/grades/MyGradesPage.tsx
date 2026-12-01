import { Alert, Box, Chip, LinearProgress, Paper, Stack, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { listMyGrades } from "../../api/notes";
import { gradeSummary } from "./summary";
import { useSession } from "../auth/useSession";
import { useAsync } from "../../utils/useAsync";
import { usePageHeading } from "../../components/usePageHeading";
import NoteStatusChip from "../../components/NoteStatusChip";
import EmptyState from "../../components/EmptyState";
import PageError from "../../components/PageError";
import { SimulationBadge } from "../../components/SimulationMode";
import { templateName } from "../encounters/noteTemplates";
import { formatDateTime } from "../../utils/format";
import { utep } from "../../theme/tokens";

const card = { p: { xs: 2, md: 2.5 }, borderRadius: "16px", boxShadow: `inset 0 0 0 1px ${utep.lineSoft}` } as const;

function fmt(value?: number | null) {
  if (value == null) return "–";
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

export default function MyGradesPage() {
  usePageHeading("My grades");
  const navigate = useNavigate();
  const { activeRole, courseId } = useSession();
  const grades = useAsync(() => (courseId ? listMyGrades(activeRole, courseId) : Promise.resolve([])), [activeRole, courseId]);

  if (grades.error) return <PageError error={grades.error} />;
  if (grades.loading && !grades.data) return <LinearProgress aria-label="Loading grades" />;
  const rows = grades.data ?? [];
  const summary = gradeSummary(rows);

  return (
    <Stack spacing={2}>
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))" }}>
        {[
          ["Overall", summary.percent == null ? "–" : `${summary.percent}%`],
          ["Graded notes", String(summary.graded)],
          ["In review", String(summary.inReview)],
          ["Returned to you", String(summary.returned)],
        ].map(([label, value]) => (
          <Paper key={label} sx={{ ...card, p: 2 }}>
            <Typography variant="body2" color="text.secondary">{label}</Typography>
            <Typography sx={{ fontSize: 28, fontWeight: 800, color: utep.navy, lineHeight: 1.2 }}>{value}</Typography>
          </Paper>
        ))}
      </Box>

      {rows.length === 0 ? (
        <Paper sx={card}>
          <EmptyState title="No submitted notes yet">When you submit a note for review, it shows here with your instructor's feedback and, once co-signed, your score.</EmptyState>
        </Paper>
      ) : rows.map((g) => (
        <Paper key={g.note.id} component="section" aria-label={`${g.patientName} grade`} sx={card}>
          <Box sx={{ display: "flex", gap: 1.5, alignItems: "flex-start", flexWrap: "wrap" }}>
            <Box sx={{ flex: 1, minWidth: 200 }}>
              {g.note.mode === "simulation" && <SimulationBadge sx={{ mb: 0.5 }} />}
              <Typography
                component="button"
                type="button"
                onClick={() => navigate(`/patients/${g.note.patientId}/notes/${g.note.id}`)}
                sx={{ all: "unset", cursor: "pointer", fontWeight: 800, fontSize: 18, color: utep.navy, "&:hover": { textDecoration: "underline" } }}
              >
                {g.patientName}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {templateName(g.note.templateId)} · MRN {g.patientMrn}
                {g.note.cosignedAt ? ` · Co-signed ${formatDateTime(g.note.cosignedAt)}${g.note.cosignedByName ? ` by ${g.note.cosignedByName}` : ""}` : g.note.signedAt ? ` · Submitted ${formatDateTime(g.note.signedAt)}` : ""}
              </Typography>
            </Box>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
              <NoteStatusChip status={g.note.status} />
              {g.released && g.total != null && (
                <Typography sx={{ fontSize: 26, fontWeight: 800, color: utep.navy, whiteSpace: "nowrap" }}>
                  {fmt(g.total)}{g.maxTotal ? <Typography component="span" sx={{ fontSize: 16, color: utep.ink2 }}> / {fmt(g.maxTotal)}</Typography> : null}
                </Typography>
              )}
            </Box>
          </Box>

          {!g.released && (
            <Alert severity={g.note.status === "returned" ? "warning" : "info"} sx={{ mt: 1.5 }}>
              {g.note.status === "returned"
                ? "Your instructor returned this note. Read the feedback, revise, and resubmit."
                : "Waiting for your instructor. Your score shows here once the note is co-signed."}
            </Alert>
          )}

          {g.criteria.length > 0 && (
            <Box sx={{ mt: 2, overflowX: "auto" }}>
              <Box component="table" sx={{ width: "100%", borderCollapse: "collapse", "& th, & td": { textAlign: "left", py: 1, px: 1, borderTop: `1px solid ${utep.lineSoft}`, verticalAlign: "top", fontSize: 14 } }}>
                <Box component="thead"><Box component="tr">
                  <Box component="th">Criterion</Box><Box component="th" sx={{ whiteSpace: "nowrap" }}>Score</Box><Box component="th">Feedback</Box>
                </Box></Box>
                <Box component="tbody">
                  {g.criteria.map((c) => (
                    <Box component="tr" key={c.id}>
                      <Box component="td" sx={{ fontWeight: 700 }}>{c.label}</Box>
                      <Box component="td" sx={{ whiteSpace: "nowrap" }}>{fmt(c.score)}{c.maxPoints != null ? ` / ${fmt(c.maxPoints)}` : ""}</Box>
                      <Box component="td">{c.feedback || "–"}</Box>
                    </Box>
                  ))}
                </Box>
              </Box>
            </Box>
          )}

          {g.overallFeedback && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle2">Overall feedback</Typography>
              <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{g.overallFeedback}</Typography>
            </Box>
          )}

          {g.note.feedback.length > 0 && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle2" sx={{ mb: 0.5 }}>Instructor comments</Typography>
              <Stack spacing={1}>
                {g.note.feedback.map((f) => (
                  <Box key={f.id} sx={{ p: 1.25, borderRadius: 1, bgcolor: f.kind === "returned" ? utep.orangeSoft : utep.page }}>
                    <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", mb: 0.25 }}>
                      {f.kind === "returned" && <Chip size="small" label="Returned" color="warning" />}
                      {f.kind === "cosigned" && <Chip size="small" label="Co-signed" color="success" />}
                      {f.sectionId && <Chip size="small" label={`Section ${f.sectionId}`} variant="outlined" />}
                      <Typography variant="caption" color="text.secondary">{f.authorName} · {formatDateTime(f.createdAt)}</Typography>
                    </Box>
                    <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{f.body || (f.kind === "cosigned" ? "Co-signed with no comment." : "")}</Typography>
                  </Box>
                ))}
              </Stack>
            </Box>
          )}
        </Paper>
      ))}
    </Stack>
  );
}
