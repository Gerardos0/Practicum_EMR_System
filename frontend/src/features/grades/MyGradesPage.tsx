import { Box, Chip, Link, Paper, Skeleton, Stack, Typography } from "@mui/material";
import ChevronRightRounded from "@mui/icons-material/ChevronRightRounded";
import GradingOutlined from "@mui/icons-material/GradingOutlined";
import HourglassEmptyOutlined from "@mui/icons-material/HourglassEmptyOutlined";
import AssignmentLateOutlined from "@mui/icons-material/AssignmentLateOutlined";
import InsightsOutlined from "@mui/icons-material/InsightsOutlined";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { listMyGrades, type MyGrade } from "../../api/notes";
import { fmtPoints, gradeStatusColor, gradeStatusLabel, gradeSummary } from "./summary";
import { useSession } from "../auth/useSession";
import { useAsync } from "../../utils/useAsync";
import { usePageHeading } from "../../components/usePageHeading";
import EmptyState from "../../components/EmptyState";
import PageError from "../../components/PageError";
import { Panel, StatCard, StatGrid } from "../dashboard/components/DashboardParts";
import { formatDate } from "../../utils/format";
import { simulation as sim, utep } from "../../theme/tokens";

export default function MyGradesPage() {
  usePageHeading("My grades");
  const { activeRole, courseId } = useSession();
  const grades = useAsync(() => (courseId ? listMyGrades(activeRole, courseId) : Promise.resolve([])), [activeRole, courseId]);

  if (grades.error) return <PageError error={grades.error} />;
  if (grades.loading && !grades.data) return <GradebookSkeleton />;
  const rows = grades.data ?? [];
  const classRows = rows.filter((g) => g.mode !== "simulation");
  const simRows = rows.filter((g) => g.mode === "simulation");
  // Class and simulation work are listed apart, and every co-signed score counts toward the grade.
  const summary = gradeSummary(rows);

  return (
    <Stack spacing={2.5}>
      <StatGrid title="Course grade">
        <StatCard
          tone="navy" icon={<InsightsOutlined fontSize="small" />}
          value={summary.percent == null ? "–" : `${summary.percent}%`}
          label={summary.possible > 0 ? `${fmtPoints(summary.earned)} of ${fmtPoints(summary.possible)} points` : "No graded work yet"}
        />
        <StatCard tone="navySoft" icon={<GradingOutlined fontSize="small" />} value={`${summary.graded} of ${summary.total}`} label="Graded" />
        <StatCard tone="navySoft" icon={<HourglassEmptyOutlined fontSize="small" />} value={summary.inReview} label="Waiting on instructor" />
        <StatCard tone={summary.toDo ? "orange" : "navySoft"} icon={<AssignmentLateOutlined fontSize="small" />} value={summary.toDo} label="Needs your work" />
      </StatGrid>

      <Panel title="Class assignments" subtitle="Your assessment charts. Open one to see your score, rubric and your instructor's comments." flush>
        {classRows.length === 0 ? (
          <Box sx={{ px: 2, pb: 2 }}>
            <EmptyState title="No assignments yet">When your instructor assigns you a case, it shows here.</EmptyState>
          </Box>
        ) : (
          <GradeTable rows={classRows} />
        )}
      </Panel>

      {simRows.length > 0 && (
        <Panel title="Simulation" subtitle="Your notes from simulation sessions, kept apart from class work." simulation flush>
          <GradeTable rows={simRows} simulation />
        </Panel>
      )}

      <Typography variant="body2" color="text.secondary" sx={{ px: 0.5 }}>
        Scores appear after your instructor co-signs your note. Practice charts are for practice and are not graded.
      </Typography>
    </Stack>
  );
}

function GradeTable({ rows, simulation = false }: { rows: MyGrade[]; simulation?: boolean }) {
  const navigate = useNavigate();
  const hover = simulation ? sim.soft : utep.page;

  return (
    <Box sx={{ overflowX: "auto" }}>
      <Box
        component="table"
        sx={{
          width: "100%", borderCollapse: "collapse", minWidth: 640, tableLayout: "fixed",
          "& th": {
            textAlign: "left", fontSize: 12, fontWeight: 700, letterSpacing: 0.3, textTransform: "uppercase",
            color: utep.ink2, px: 2, py: 1, borderBottom: `1px solid ${utep.lineSoft}`, whiteSpace: "nowrap",
          },
          "& td": { px: 2, py: 1.5, borderBottom: `1px solid ${utep.lineSoft}`, verticalAlign: "middle", fontSize: 14 },
          "& tbody tr": { cursor: "pointer", transition: "background-color 120ms ease" },
          "& tbody tr:hover": { bgcolor: hover },
          "& tbody tr:last-of-type td": { borderBottom: "none" },
        }}
      >
        {/* Fixed widths keep the class and simulation tables lined up. */}
        <colgroup>
          <col />
          <col style={{ width: 170 }} />
          <col style={{ width: 140 }} />
          <col style={{ width: 120 }} />
          <col style={{ width: 52 }} />
        </colgroup>
        <Box component="thead">
          <Box component="tr">
            <Box component="th">Assignment</Box>
            <Box component="th">Status</Box>
            <Box component="th">Submitted</Box>
            <Box component="th" sx={{ textAlign: "right !important" }}>Score</Box>
            <Box component="th" aria-label="Open" />
          </Box>
        </Box>
        <Box component="tbody">
          {rows.map((g) => {
            const to = `/grades/${g.patientId}`;
            return (
              <Box component="tr" key={g.patientId} onClick={() => navigate(to)}>
                <Box component="td">
                  <Link
                    component={RouterLink} to={to} underline="hover"
                    onClick={(e) => e.stopPropagation()}
                    sx={{ fontWeight: 700, color: utep.navy, fontSize: 15 }}
                  >
                    {g.patientName}
                  </Link>
                  <Typography variant="body2" color="text.secondary" noWrap>
                    {[g.visitType, g.reason].filter(Boolean).join(" · ") || `MRN ${g.patientMrn}`}
                  </Typography>
                </Box>
                <Box component="td">
                  <Chip
                    size="small" label={gradeStatusLabel[g.status]} color={gradeStatusColor[g.status]}
                    variant={g.status === "not_started" || g.status === "draft" ? "outlined" : "filled"}
                  />
                </Box>
                <Box component="td" sx={{ whiteSpace: "nowrap", color: utep.ink2 }}>
                  {g.note?.signedAt ? formatDate(g.note.signedAt) : "–"}
                </Box>
                <Box component="td" sx={{ textAlign: "right", whiteSpace: "nowrap" }}>
                  <Score grade={g} />
                </Box>
                <Box component="td" sx={{ color: utep.ink2 }}>
                  <ChevronRightRounded aria-hidden />
                </Box>
              </Box>
            );
          })}
        </Box>
      </Box>
    </Box>
  );
}

function Score({ grade }: { grade: MyGrade }) {
  const possible = grade.maxTotal ?? grade.pointsPossible;
  if (grade.released && grade.total != null) {
    const pct = possible ? Math.round((grade.total / possible) * 100) : null;
    return (
      <Box>
        <Typography component="span" sx={{ fontWeight: 800, fontSize: 16, color: utep.navy }}>{fmtPoints(grade.total)}</Typography>
        {possible ? <Typography component="span" sx={{ color: utep.ink2 }}> / {fmtPoints(possible)}</Typography> : null}
        {pct != null && <Typography variant="body2" color="text.secondary">{pct}%</Typography>}
      </Box>
    );
  }
  return (
    <Typography component="span" sx={{ color: utep.ink2 }} title="Your score shows after your instructor co-signs">
      –{possible ? ` / ${fmtPoints(possible)}` : ""}
    </Typography>
  );
}

function GradebookSkeleton() {
  return (
    <Stack spacing={2.5} aria-busy="true" aria-label="Loading grades">
      <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))" }}>
        {[0, 1, 2, 3].map((i) => <Skeleton key={i} variant="rounded" height={64} />)}
      </Box>
      <Paper sx={{ borderRadius: "16px", boxShadow: "none", p: 2 }}>
        <Skeleton width={180} height={28} />
        {[0, 1, 2].map((i) => <Skeleton key={i} height={52} />)}
      </Paper>
    </Stack>
  );
}
