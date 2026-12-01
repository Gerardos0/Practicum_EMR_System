import { useRef, useState } from "react";
import { Alert, Button, Typography } from "@mui/material";
import { saveCaseRubric, uploadCaseRubric } from "../../api/cases";
import CourseRubricPanel from "../encounters/components/CourseRubricPanel";
import RubricCriteriaEditor from "../encounters/components/RubricCriteriaEditor";
import type { GradingGuide, Role } from "../../types";

export default function CaseRubricPanel({ role, caseId, initial }: { role: Role; caseId: string; initial?: GradingGuide | null }) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [guide, setGuide] = useState<GradingGuide | null>(initial ?? null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState("");

  return (
    <>
      <Typography component="h2" variant="h6">Case rubric</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        Students can read this rubric, and see their scores once you co-sign. If you leave it blank, the course rubric is used. After an upload, check the criteria and fix anything the file didn't convert cleanly.
      </Typography>
      <input
        ref={fileInput}
        hidden
        type="file"
        accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        onChange={async (event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (!file) return;
          setError("");
          try {
            setGuide(await uploadCaseRubric(role, caseId, file));
            setEditing(true);
          } catch (e) {
            setError((e as Error).message);
          }
        }}
      />
      <Button variant="outlined" onClick={() => fileInput.current?.click()}>Upload PDF or Word rubric</Button>
      {!editing && (
        <Button sx={{ ml: 1 }} onClick={() => { setSaved(""); setEditing(true); }}>
          {guide?.criteria?.length ? "Edit criteria" : "Type criteria instead"}
        </Button>
      )}
      {error && <Alert severity="error" sx={{ mt: 1.5 }}>{error}</Alert>}
      {saved && <Alert severity="success" sx={{ mt: 1.5 }} onClose={() => setSaved("")}>{saved}</Alert>}
      {editing ? (
        <RubricCriteriaEditor
          criteria={guide?.criteria ?? []}
          onCancel={() => setEditing(false)}
          onSave={async (criteria) => {
            setGuide(await saveCaseRubric(role, caseId, criteria));
            setEditing(false);
            setSaved("Rubric criteria saved.");
          }}
        />
      ) : (
        <CourseRubricPanel guide={guide ? { ...guide, source: "case" } : null} title="Case rubric" />
      )}
    </>
  );
}
