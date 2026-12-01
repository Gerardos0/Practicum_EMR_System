import { Box, Button, Typography } from "@mui/material";
import type { PatientRow } from "../../api/patients";
import type { Patient } from "../../types";
import { canChartPatient } from "../chart/access";
import NoteStatusChip from "../../components/NoteStatusChip";
import CensusRow from "../../components/CensusRow";
import { hasAbnormalResults, visitLine } from "./tracker";
import { phaseChip } from "./simulation";

const WIDE = "@container (min-width: 720px)";

interface Props {
  row: PatientRow;
  isStudent: boolean;
  userId: string;
  canAssign?: boolean;
  canReset?: boolean;
  onOpen: () => void;
  onReset?: () => void;
  onUnassign?: () => void;
  primary?: string;
  secondary?: string;
  noteCaption?: string;
}

export default function TrackerRow({
  row, isStudent, userId, canAssign = false, canReset = false, onOpen, onReset, onUnassign, primary, secondary, noteCaption,
}: Props) {
  const p = row.patient;
  const chartable = canChartPatient(isStudent ? "student" : "instructor", p, userId);
  const viewOnly = isStudent && !chartable;
  const abnormal = hasAbnormalResults(p);
  const initials = `${p.firstName[0] ?? ""}${p.lastName[0] ?? ""}`.toUpperCase();
  const sex = p.sexAtBirth === "Male" ? "M" : p.sexAtBirth === "Female" ? "F" : p.sexAtBirth;
  const phase = p.mode === "simulation" ? phaseChip(p.simulationPhase).label : "";

  return (
    <CensusRow
      initials={initials}
      title={`${p.lastName}, ${p.firstName}${!isStudent && row.ownerName ? ` · ${row.ownerName}` : ""}`}
      meta={`${p.ageYears}y ${sex} · ${assignmentLabel(p, isStudent || !row.ownerName ? undefined : "Assigned case", isStudent)}${phase ? ` · ${phase}` : ""}${abnormal ? " · Abnormal results" : ""}`}
      primary={primary ?? visitLine(p)}
      secondary={secondary ?? (p.chiefComplaint || "No chief complaint")}
      highlight={abnormal}
      simulation={p.mode === "simulation"}
      onOpen={onOpen}
      ariaLabel={`Open chart for ${p.lastName}, ${p.firstName}${abnormal ? ", abnormal results" : ""}`}
      note={(
        <Box>
          <NoteStatusChip status={row.latestNote?.status} />
          {noteCaption && (
            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.25 }}>
              {noteCaption}
            </Typography>
          )}
        </Box>
      )}
      actions={(
        <>
          {p.mode === "practice" && canReset && onReset && (
            <Button size="small" color="inherit" onClick={onReset} sx={{ display: "none", [WIDE]: { display: "inline-flex" } }}>
              Reset
            </Button>
          )}
          {p.mode === "assessment" && canAssign && row.patient.ownerId && onUnassign && row.latestNote?.status !== "cosigned" && (
            <Button size="small" color="inherit" onClick={onUnassign} sx={{ display: "none", [WIDE]: { display: "inline-flex" } }}>
              Remove
            </Button>
          )}
          {p.mode === "simulation" && canAssign && onUnassign && (
            <Button size="small" color="inherit" onClick={onUnassign} sx={{ display: "none", [WIDE]: { display: "inline-flex" } }}>
              End
            </Button>
          )}
          <Button
            size="small"
            variant={viewOnly ? "outlined" : "contained"}
            color={viewOnly ? "primary" : "secondary"}
            onClick={onOpen}
          >
            {viewOnly ? "Review" : "Open"}
          </Button>
        </>
      )}
    />
  );
}

function assignmentLabel(patient: Patient, ownerName?: string, isStudent = false) {
  if (patient.mode === "simulation") {
    return patient.viewerStation ? `Simulation · ${patient.viewerStation}` : "Simulation";
  }
  if (ownerName) return ownerName;
  // A student only sees their own assigned cases, so their name on every row is noise.
  if (isStudent && patient.mode === "assessment") return "Assigned to you";
  if (patient.mode === "practice") return patient.practiceLabel || "Practice";
  if (!patient.ownerId) return "Unassigned";
  return "Assigned";
}
