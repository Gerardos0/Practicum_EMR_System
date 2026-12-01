import { useState } from "react";
import { Alert, Box, Button, LinearProgress } from "@mui/material";
import AssignmentLateOutlined from "@mui/icons-material/AssignmentLateOutlined";
import HourglassEmptyOutlined from "@mui/icons-material/HourglassEmptyOutlined";
import InsightsOutlined from "@mui/icons-material/InsightsOutlined";
import ReplayOutlined from "@mui/icons-material/ReplayOutlined";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { listPatients, type PatientRow } from "../../api/patients";
import { listMyGrades } from "../../api/notes";
import { caseloadHref, matchesCaseload } from "../patients/caseload";
import { patientChartPath } from "../patients/simulation";
import { rowsInScope } from "../patients/boardLists";
import TrackerRow from "../patients/TrackerRow";
import { useSession } from "../auth/useSession";
import { useAsync } from "../../utils/useAsync";
import EmptyState from "../../components/EmptyState";
import { Panel, StatCard, StatGrid } from "./components/DashboardParts";
import { gradeSummary } from "../grades/summary";
import { since } from "./dashboardFormat";

const listSx = { listStyle: "none", m: 0, p: 0, containerType: "inline-size" } as const;

// What the student should look at first: returned work, then work not yet submitted, then work waiting on
// the instructor, then graded work.
const ORDER: Record<string, number> = { returned: 0, draft: 1, none: 1, signed: 2, pending_review: 2, cosigned: 3 };
const rank = (row: PatientRow) => ORDER[row.latestNote?.status ?? "none"] ?? 1;

/**
 * The student's home: one row of counts that each lead somewhere, the assigned cases in the order to work
 * them, and the practice cases. Everything else (all patients, labs, notes) lives on the chart and the
 * patient list, so it isn't repeated here.
 */
/**
 * `caseLists={false}` keeps only the alert and the counts. Pharmacy courses show their medication worklist
 * under the counts, and that worklist already lists the assigned and practice cases.
 */
export default function StudentDashboard({ caseLists = true }: { caseLists?: boolean }) {
  const navigate = useNavigate();
  const { user, activeRole, courseId } = useSession();
  const patients = useAsync(() => listPatients(activeRole, courseId), [activeRole, courseId]);
  const grades = useAsync(() => (courseId ? listMyGrades(activeRole, courseId) : Promise.resolve([])), [activeRole, courseId]);
  const [now] = useState(() => Date.now());

  if (patients.loading && !patients.data) return <LinearProgress aria-label="Loading your dashboard" />;

  // Class work only. Simulation patients are on the Simulation page.
  const rows = rowsInScope(patients.data ?? [], "class");
  const assigned = rows.filter((r) => matchesCaseload(r, "assigned", user.id)).sort((a, b) => rank(a) - rank(b));
  const practice = rows.filter((r) => matchesCaseload(r, "practice", user.id));
  const returned = assigned.filter((r) => r.latestNote?.status === "returned");
  const toDo = assigned.filter((r) => !r.latestNote || r.latestNote.status === "draft");
  const waiting = assigned.filter((r) => r.latestNote?.status === "pending_review");
  const doseFlags = rows.filter((r) => (r.openFlagCount ?? 0) > 0);
  const summary = grades.data ? gradeSummary(grades.data) : undefined;

  const open = (row: PatientRow) => navigate(patientChartPath(row.patient));

  return (
    <Box sx={{ display: "grid", gap: 2.5 }}>
      {doseFlags.length > 0 && (
        <Alert
          severity="warning"
          action={<Button color="inherit" size="small" component={RouterLink} to={caseloadHref("flags")}>Review</Button>}
        >
          {doseFlags.length === 1 ? "One chart has a dose to check." : `${doseFlags.length} charts have doses to check.`}
        </Alert>
      )}

      <StatGrid title="At a glance">
        <StatCard
          label="Returned to you"
          value={returned.length}
          tone={returned.length ? "orange" : "navySoft"}
          to={caseloadHref("returned")}
          icon={<ReplayOutlined fontSize="small" />}
        />
        <StatCard
          label="To do"
          value={toDo.length}
          tone={toDo.length ? "orangeSoft" : "navySoft"}
          to={caseloadHref("assigned")}
          icon={<AssignmentLateOutlined fontSize="small" />}
        />
        <StatCard
          label="Waiting on instructor"
          value={waiting.length}
          tone="navySoft"
          to={caseloadHref("awaiting")}
          icon={<HourglassEmptyOutlined fontSize="small" />}
        />
        <StatCard
          label={summary && summary.possible > 0 ? `Course grade · ${summary.graded} graded` : "Course grade"}
          value={summary?.percent == null ? "–" : `${summary.percent}%`}
          tone="navy"
          to="/grades"
          icon={<InsightsOutlined fontSize="small" />}
        />
      </StatGrid>

      {caseLists && (
        <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: { xs: "1fr", lg: "1.6fr 1fr" }, alignItems: "start" }}>
          <Panel title="Your assigned cases" action={{ label: "My grades", to: "/grades" }} accent flush={assigned.length > 0}>
            {assigned.length === 0 ? (
              <EmptyState title="No assigned cases yet">When your instructor assigns you a case, it shows here.</EmptyState>
            ) : (
              <Box component="ul" aria-label="Your assigned cases" sx={listSx}>
                {assigned.map((row) => (
                  <TrackerRow
                    key={row.patient.id}
                    row={row}
                    isStudent
                    userId={user.id}
                    onOpen={() => open(row)}
                    noteCaption={row.latestNote && row.latestNote.status !== "cosigned" ? since(row.latestNote.updatedAt, now) : undefined}
                  />
                ))}
              </Box>
            )}
          </Panel>

          <Panel title="Practice cases" action={{ label: "All patients", to: "/patients" }} flush={practice.length > 0}>
            {practice.length === 0 ? (
              <EmptyState title="No practice cases">Practice patients for this course show up here.</EmptyState>
            ) : (
              <Box component="ul" aria-label="Practice cases" sx={listSx}>
                {practice.map((row) => (
                  <TrackerRow key={row.patient.id} row={row} isStudent userId={user.id} onOpen={() => open(row)} />
                ))}
              </Box>
            )}
          </Panel>
        </Box>
      )}
    </Box>
  );
}
