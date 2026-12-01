import { Alert, Box, Button, Chip, Paper, Skeleton, Stack, Typography } from "@mui/material";
import { Link as RouterLink, useParams } from "react-router-dom";
import { listMyGrades, type MyGrade } from "../../api/notes";
import { fmtPoints, gradeStatusColor, gradeStatusLabel, nextStep, notePath } from "./summary";
import { useSession } from "../auth/useSession";
import { useAsync } from "../../utils/useAsync";
import { usePageHeading } from "../../components/usePageHeading";
import BackLink from "../../components/BackLink";
import EmptyState from "../../components/EmptyState";
import PageError from "../../components/PageError";
import { SimulationBadge } from "../../components/SimulationMode";
import { TEMPLATES, templateName } from "../encounters/noteTemplates";
import { formatDateTime } from "../../utils/format";
import { simulation as sim, utep } from "../../theme/tokens";
import type { NoteTemplateId } from "../../types";

const card = { p: { xs: 2, md: 2.5 }, borderRadius: "16px", boxShadow: "none" } as const;

const SECTION_NAMES: Record<string, string> = { S: "Subjective", O: "Objective", MR: "Medication review", A: "Assessment", P: "Plan" };

export default function GradeDetailPage() {
  const { patientId } = useParams();
  const { activeRole, courseId } = useSession();
  const grades = useAsync(() => (courseId ? listMyGrades(activeRole, courseId) : Promise.resolve([])), [activeRole, courseId]);
  const grade = grades.data?.find((g) => g.patientId === patientId);
  usePageHeading(grade ? grade.patientName : "Assignment");

  if (grades.error) return <PageError error={grades.error} />;
  if (grades.loading && !grades.data) {
    return (
      <Stack spacing={2} aria-busy="true" aria-label="Loading assignment">
        <Skeleton width={140} />
        <Skeleton variant="rounded" height={120} />
        <Skeleton variant="rounded" height={240} />
      </Stack>
    );
  }
  if (!grade) {
    return (
      <Stack spacing={2}>
        <BackLink to="/grades" label="My grades" />
        <Paper sx={card}>
          <EmptyState title="This assignment isn't in your gradebook">It may have been removed or belong to another course.</EmptyState>
        </Paper>
      </Stack>
    );
  }
  return <Detail grade={grade} />;
}

function Detail({ grade: g }: { grade: MyGrade }) {
  const isSim = g.mode === "simulation";
  const possible = g.maxTotal ?? g.pointsPossible;
  const pct = g.released && g.total != null && possible ? Math.round((g.total / possible) * 100) : null;
  const action = actionFor(g);

  return (
    <Stack spacing={2}>
      <BackLink to="/grades" label="My grades" />

      <Paper
        component="section" aria-label="Assignment summary"
        sx={{ ...card, ...(isSim ? { borderTop: `4px solid ${sim.red}` } : { borderTop: `4px solid ${utep.orange}` }) }}
      >
        <Box sx={{ display: "flex", gap: 2, alignItems: "flex-start", flexWrap: "wrap" }}>
          <Box sx={{ flex: 1, minWidth: 240 }}>
            {isSim && <SimulationBadge sx={{ mb: 0.75 }} />}
            <Typography component="h2" sx={{ fontWeight: 800, fontSize: 22, color: utep.navy, lineHeight: 1.2 }}>
              {g.patientName}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.25 }}>
              {[g.visitType, g.reason].filter(Boolean).join(" · ")}
            </Typography>
            <Box component="dl" sx={{ m: 0, mt: 1.5, display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 2, rowGap: 0.5, fontSize: 14 }}>
              <Meta label="Note" value={g.note ? templateName(g.note.templateId) : "Not started"} />
              <Meta label="MRN" value={g.patientMrn} />
              {g.note?.signedAt && <Meta label="Submitted" value={formatDateTime(g.note.signedAt)} />}
              {g.note?.cosignedAt && (
                <Meta label="Graded" value={`${formatDateTime(g.note.cosignedAt)}${g.note.cosignedByName ? ` by ${g.note.cosignedByName}` : ""}`} />
              )}
            </Box>
          </Box>

          <Box sx={{ textAlign: "right", minWidth: 160 }}>
            <Chip
              label={gradeStatusLabel[g.status]} color={gradeStatusColor[g.status]}
              variant={g.status === "not_started" || g.status === "draft" ? "outlined" : "filled"}
            />
            <Box sx={{ mt: 1 }}>
              {g.released && g.total != null ? (
                <>
                  <Typography component="span" sx={{ fontSize: 40, fontWeight: 800, color: utep.navy, lineHeight: 1 }}>{fmtPoints(g.total)}</Typography>
                  {possible ? <Typography component="span" sx={{ fontSize: 18, color: utep.ink2 }}> / {fmtPoints(possible)}</Typography> : null}
                  {pct != null && <Typography sx={{ fontWeight: 700, color: utep.ink2 }}>{pct}%</Typography>}
                </>
              ) : (
                <Typography sx={{ color: utep.ink2 }}>
                  {possible ? `Out of ${fmtPoints(possible)} points` : "Not graded yet"}
                </Typography>
              )}
            </Box>
          </Box>
        </Box>

        <Alert
          severity={g.status === "returned" ? "warning" : g.status === "cosigned" ? "success" : "info"}
          sx={{ mt: 2 }}
          action={action ? <Button component={RouterLink} to={action.to} color="inherit" size="small" sx={{ fontWeight: 700 }}>{action.label}</Button> : undefined}
        >
          {nextStep(g)}
        </Alert>
      </Paper>

      {g.released && g.criteria.length > 0 && (
        <Paper component="section" aria-label="Rubric" sx={card}>
          <Typography component="h3" variant="h6" sx={{ fontSize: 16, color: utep.navy, mb: 1 }}>Rubric</Typography>
          <Box sx={{ overflowX: "auto" }}>
            <Box
              component="table"
              sx={{
                width: "100%", borderCollapse: "collapse", minWidth: 520,
                "& th, & td": { textAlign: "left", py: 1, px: 1, borderTop: `1px solid ${utep.lineSoft}`, verticalAlign: "top", fontSize: 14 },
                "& th": { fontSize: 12, textTransform: "uppercase", letterSpacing: 0.3, color: utep.ink2, borderTop: "none" },
              }}
            >
              <Box component="thead"><Box component="tr">
                <Box component="th">Criterion</Box>
                <Box component="th" sx={{ whiteSpace: "nowrap" }}>Points</Box>
                <Box component="th">Feedback</Box>
              </Box></Box>
              <Box component="tbody">
                {g.criteria.map((c) => (
                  <Box component="tr" key={c.id}>
                    <Box component="td" sx={{ fontWeight: 700, width: "28%" }}>{c.label}</Box>
                    <Box component="td" sx={{ whiteSpace: "nowrap" }}>{fmtPoints(c.score)}{c.maxPoints != null ? ` / ${fmtPoints(c.maxPoints)}` : ""}</Box>
                    <Box component="td">{c.feedback || "–"}</Box>
                  </Box>
                ))}
                <Box component="tr" sx={{ "& td": { fontWeight: 800, color: utep.navy, borderTop: `2px solid ${utep.line} !important` } }}>
                  <Box component="td">Total</Box>
                  <Box component="td" sx={{ whiteSpace: "nowrap" }}>{fmtPoints(g.total)}{possible ? ` / ${fmtPoints(possible)}` : ""}</Box>
                  <Box component="td">{pct != null ? `${pct}%` : ""}</Box>
                </Box>
              </Box>
            </Box>
          </Box>
        </Paper>
      )}

      {g.released && g.overallFeedback && (
        <Paper component="section" aria-label="Overall feedback" sx={card}>
          <Typography component="h3" variant="h6" sx={{ fontSize: 16, color: utep.navy, mb: 0.5 }}>Overall feedback</Typography>
          <Typography sx={{ whiteSpace: "pre-wrap" }}>{g.overallFeedback}</Typography>
        </Paper>
      )}

      {g.note && g.note.feedback.length > 0 && (
        <Paper component="section" aria-label="Instructor comments" sx={card}>
          <Typography component="h3" variant="h6" sx={{ fontSize: 16, color: utep.navy, mb: 1 }}>Instructor comments</Typography>
          <Stack spacing={1}>
            {[...g.note.feedback].sort((a, b) => a.createdAt.localeCompare(b.createdAt)).map((f) => (
              <Box key={f.id} sx={{ p: 1.5, borderRadius: 1, bgcolor: f.kind === "returned" ? utep.orangeSoft : utep.page }}>
                <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", mb: 0.5 }}>
                  {f.kind === "returned" && <Chip size="small" label="Returned" color="warning" />}
                  {f.kind === "cosigned" && <Chip size="small" label="Co-signed" color="success" />}
                  {f.sectionId && <Chip size="small" variant="outlined" label={SECTION_NAMES[f.sectionId] ?? `Section ${f.sectionId}`} />}
                  <Typography variant="caption" color="text.secondary">{f.authorName} · {formatDateTime(f.createdAt)}</Typography>
                </Box>
                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                  {f.body || (f.kind === "cosigned" ? "Co-signed with no comment." : "")}
                </Typography>
              </Box>
            ))}
          </Stack>
        </Paper>
      )}

      {g.note && <Submission grade={g} />}
    </Stack>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <>
      <Box component="dt" sx={{ color: utep.ink2, fontWeight: 600 }}>{label}</Box>
      <Box component="dd" sx={{ m: 0 }}>{value}</Box>
    </>
  );
}

function actionFor(g: MyGrade): { label: string; to: string } | null {
  const to = notePath(g);
  switch (g.status) {
    case "not_started": return { label: "Open chart", to };
    case "draft": return { label: "Continue note", to };
    case "returned": return { label: "Revise note", to };
    default: return { label: "View note", to };
  }
}

/** The note as the student wrote it, laid out by the template's sections. */
function Submission({ grade: g }: { grade: MyGrade }) {
  const note = g.note!;
  const template = TEMPLATES[note.templateId as NoteTemplateId];
  const content = note.content ?? {};
  const known = new Set<string>();
  const sections = (template?.sections ?? []).map((section) => {
    const fields = section.fields
      .map((field) => {
        known.add(field.id);
        // Diagnoses are stored on the note, not in the text fields. The med list lives on the chart.
        if (field.kind === "icd10") {
          return { label: field.label, value: (note.diagnoses ?? []).map((d) => `${d.code} ${d.label}`).join("\n") };
        }
        if (field.kind === "medrec") return { label: field.label, value: "" };
        return { label: field.label, value: (content[field.id] ?? "").trim() };
      })
      .filter((field) => field.value);
    return { title: section.title, fields };
  }).filter((section) => section.fields.length > 0);
  const extra = Object.entries(content).filter(([key, value]) => !known.has(key) && value?.trim());
  if (sections.length === 0 && extra.length === 0) return null;

  return (
    <Paper component="section" aria-label="Your note" sx={card}>
      <Typography component="h3" variant="h6" sx={{ fontSize: 16, color: utep.navy }}>Your note</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
        {templateName(note.templateId)}{note.status === "draft" ? " · draft, not submitted yet" : ""}
      </Typography>
      <Stack spacing={1.5}>
        {sections.map((section) => (
          <Box key={section.title}>
            <Typography variant="subtitle2" sx={{ color: utep.navy }}>{section.title}</Typography>
            {section.fields.map((field) => (
              <Box key={field.label} sx={{ mt: 0.5 }}>
                {section.fields.length > 1 && <Typography variant="caption" color="text.secondary">{field.label}</Typography>}
                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{field.value}</Typography>
              </Box>
            ))}
          </Box>
        ))}
        {extra.map(([key, value]) => (
          <Box key={key}>
            <Typography variant="subtitle2" sx={{ color: utep.navy }}>{key}</Typography>
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{value}</Typography>
          </Box>
        ))}
      </Stack>
    </Paper>
  );
}
