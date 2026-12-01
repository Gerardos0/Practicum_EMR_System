import { useRef, useState } from "react";
import { Alert, Box, Button, MenuItem, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { listPatients } from "../../api/patients";
import { downloadChartTime, downloadGrades, getActivity, getCourse, saveGradingGuide, uploadGradingGuide } from "../../api/courses";
import { useSession } from "../auth/useSession";
import { can } from "../../utils/permissions";
import { useAsync } from "../../utils/useAsync";
import { formatDateTime } from "../../utils/format";
import { usePageHeading } from "../../components/usePageHeading";
import CourseRubricPanel from "../encounters/components/CourseRubricPanel";
import RubricCriteriaEditor from "../encounters/components/RubricCriteriaEditor";
import NoteTemplateAuthor from "../encounters/components/NoteTemplateAuthor";

function iso(day: Date) {
  const month = String(day.getMonth() + 1).padStart(2, "0");
  const date = String(day.getDate()).padStart(2, "0");
  return `${day.getFullYear()}-${month}-${date}`;
}

export default function TeachingPage() {
  usePageHeading("Grades and time");
  const { activeRole, courseId } = useSession();
  const course = useAsync(() => getCourse(courseId), [courseId]);
  const fileInput = useRef<HTMLInputElement>(null);
  const [caseKey, setCaseKey] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [editingRubric, setEditingRubric] = useState(false);
  const [start, setStart] = useState(() => {
    const day = new Date();
    day.setDate(day.getDate() - 30);
    return iso(day);
  });
  const [end, setEnd] = useState(() => iso(new Date()));
  const activity = useAsync(
    () => getActivity(courseId, activeRole, start, end),
    [courseId, activeRole, start, end],
  );
  // Grade export picks a case from the charts assigned in this course (one entry per case).
  const assigned = useAsync(() => listPatients(activeRole, courseId), [activeRole, courseId]);
  const caseOptions = (() => {
    const byKey = new Map<string, { key: string; label: string; names: string[]; students: number }>();
    for (const row of assigned.data ?? []) {
      const p = row.patient;
      if (p.mode !== "assessment" || !p.caseTemplateId) continue;
      const name = `${p.lastName}, ${p.firstName}`;
      const entry = byKey.get(p.caseTemplateId) ?? { key: p.caseTemplateId, label: "", names: [] as string[], students: 0 };
      if (!entry.names.includes(name)) entry.names.push(name);
      entry.label = entry.names.join(" / ");
      entry.students += 1;
      byKey.set(p.caseTemplateId, entry);
    }
    return [...byKey.values()].sort((a, b) => a.label.localeCompare(b.label));
  })();
  const canUpload = can(activeRole, "case:author") || can(activeRole, "course:manage_access");

  return (
    <Stack spacing={2}>
      <Typography variant="body2" color="text.secondary">
        Excel exports for this course. Case masters are not included. Blackboard is not connected.
      </Typography>
      {message && <Alert severity="success" onClose={() => setMessage("")}>{message}</Alert>}
      {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
      <Paper sx={{ p: 2.5, borderRadius: "16px" }}>
        <Typography component="h2" variant="h6">Rubric</Typography>
        {editingRubric && courseId ? (
          <RubricCriteriaEditor
            criteria={course.data?.gradingGuide?.criteria ?? []}
            onCancel={() => setEditingRubric(false)}
            onSave={async (criteria) => {
              course.setData(await saveGradingGuide(courseId, criteria));
              setEditingRubric(false);
              setMessage("Rubric criteria saved. Students can read the rubric; scores stay hidden.");
            }}
          />
        ) : (
          <CourseRubricPanel guide={course.data?.gradingGuide} fileName={course.data?.rubricFileName} />
        )}
        {canUpload && !editingRubric && (
          <Button sx={{ mt: 1.5, mr: 1 }} onClick={() => setEditingRubric(true)}>
            {course.data?.gradingGuide?.criteria?.length ? "Edit criteria" : "Type criteria instead"}
          </Button>
        )}
        {canUpload && (
          <>
            <input ref={fileInput} hidden type="file" accept=".pdf,.docx" onChange={async (event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (!file) return;
              setError("");
              try {
                course.setData(await uploadGradingGuide(courseId, file));
                setMessage(`${file.name} was converted into scoring criteria. Check them below and fix anything that didn't convert cleanly.`);
                setEditingRubric(true);
              } catch (e) {
                setError((e as Error).message);
              }
            }} />
            <Button sx={{ mt: 1.5 }} variant="outlined" onClick={() => fileInput.current?.click()}>Upload PDF or Word rubric</Button>
          </>
        )}
      </Paper>
      <Paper sx={{ p: 2.5, borderRadius: "16px" }}>
        <Typography component="h2" variant="h6" sx={{ mb: 1.5 }}>Grade export</Typography>
        <TextField
          select label="Case" value={caseKey} onChange={(e) => setCaseKey(e.target.value)}
          helperText={caseOptions.length ? "One row per student who has this case." : "No cases are assigned in this course yet."}
          sx={{ mr: 1, mb: 1, minWidth: 280 }}
        >
          {caseOptions.map((option) => (
            <MenuItem key={option.key} value={option.key}>
              {option.label} ({option.students} {option.students === 1 ? "student" : "students"})
            </MenuItem>
          ))}
        </TextField>
        <Button variant="contained" disabled={!caseKey.trim()} onClick={async () => {
          setError("");
          try { await downloadGrades(courseId, activeRole, caseKey.trim()); }
          catch (e) { setError((e as Error).message); }
        }}>Download grades</Button>
      </Paper>
      <Paper sx={{ p: 2.5, borderRadius: "16px" }}>
        <Typography component="h2" variant="h6" sx={{ mb: 1 }}>Student activity</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
          One row per student. Minutes count while the chart is open and the student is active.
        </Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ mb: 2, alignItems: { sm: "center" } }}>
          <TextField size="small" type="date" label="From" value={start} onChange={(e) => setStart(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
          <TextField size="small" type="date" label="To" value={end} onChange={(e) => setEnd(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
          <Button variant="outlined" disabled={!start || !end} onClick={async () => {
            setError("");
            try { await downloadChartTime(courseId, activeRole, start, end); }
            catch (e) { setError((e as Error).message); }
          }}>Download Excel</Button>
        </Stack>
        {activity.error && <Alert severity="error" sx={{ mb: 1.5 }}>{activity.error.message}</Alert>}
        <Box sx={{ overflowX: "auto" }}>
          <Table size="small" aria-label="Student activity">
            <TableHead>
              <TableRow>
                <TableCell>Student</TableCell>
                <TableCell>Last sign-in</TableCell>
                <TableCell align="right">Sessions</TableCell>
                <TableCell align="right">Active minutes</TableCell>
                <TableCell align="right">Charts opened</TableCell>
                <TableCell align="right">Notes started</TableCell>
                <TableCell align="right">Notes submitted</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {(activity.data?.rows ?? []).map((row) => (
                <TableRow key={row.userId}>
                  <TableCell>{row.student}</TableCell>
                  <TableCell>{row.lastSignIn ? formatDateTime(row.lastSignIn) : "—"}</TableCell>
                  <TableCell align="right">{row.sessions}</TableCell>
                  <TableCell align="right">{row.activeMinutes}</TableCell>
                  <TableCell align="right">{row.chartsOpened}</TableCell>
                  <TableCell align="right">{row.notesStarted}</TableCell>
                  <TableCell align="right">{row.notesSubmitted}</TableCell>
                </TableRow>
              ))}
              {!activity.loading && (activity.data?.rows.length ?? 0) === 0 && (
                <TableRow><TableCell colSpan={7}>No students on this roster.</TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </Box>
      </Paper>
      <NoteTemplateAuthor role={activeRole} courseId={courseId} />
    </Stack>
  );
}
