import { useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, MenuItem, Paper, Stack, TextField, Typography,
} from "@mui/material";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import CheckCircleRounded from "@mui/icons-material/CheckCircleRounded";
import type { AllergyCategory, Patient, Visit } from "../../types";
import { addAllergy, removeAllergy } from "../../api/chart";
import { markVisitReview } from "../../api/patients";
import { useSession } from "../auth/useSession";
import { canEditSection } from "../chart/access";
import { formatDateTime } from "../../utils/format";
import { utep } from "../../theme/tokens";
import { VitalsPanel } from "../simulationVisit/VisitPanels";
import MedicationsTab from "../medications/MedicationsTab";
import type { RoomingChecks } from "./officeVisit";
import type { ChartTrack } from "../discipline/track";
import MedicationHistoryPanel from "../pharmacy/MedicationHistoryPanel";

const card = { p: 2.5, borderRadius: "16px" } as const;
const titleSx = { color: utep.navy, fontSize: 18 } as const;
const CATEGORIES: { id: AllergyCategory; label: string }[] = [
  { id: "medication", label: "Medication" },
  { id: "food", label: "Food" },
  { id: "environmental", label: "Environmental" },
];

function Reviewed({ at, by }: { at?: string | null; by?: string | null }) {
  if (!at) return null;
  return (
    <Typography variant="body2" sx={{ display: "flex", alignItems: "center", gap: 0.5, color: "#0D652D", fontWeight: 600 }}>
      <CheckCircleRounded sx={{ fontSize: 18 }} aria-hidden />
      Reviewed{by ? ` by ${by}` : ""} · {formatDateTime(at)}
    </Typography>
  );
}

const INTRO: Record<ChartTrack, string> = {
  general: "Rooming: take this visit's vitals, then confirm allergies and medications with the patient.",
  pharmacy: "Medication history: take this visit's vitals, confirm allergies, then go through each medication with the patient.",
  physical_therapy: "Intake: have the patient rate their pain (add a Pain vital, 0-10), screen vitals if needed, and confirm allergies and medications.",
};

export default function RoomingPanel({
  patient: p, visit, checks, canAct, onChange, track = "general",
}: { patient: Patient; visit: Visit | undefined; checks: RoomingChecks; canAct: boolean; onChange: (patient: Patient) => void; track?: ChartTrack }) {
  const { user, activeRole } = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [allergy, setAllergy] = useState({ substance: "", category: "medication" as AllergyCategory, reaction: "" });
  const editAllergies = canAct && canEditSection(activeRole, p, "allergies", user.id);
  const activeMeds = p.medications.filter((m) => (m.status ?? "active") === "active");

  const review = async (section: "allergies" | "medications") => {
    setBusy(true);
    setError("");
    try {
      onChange(await markVisitReview(activeRole, p.id, section));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={2.5}>
      {error && <Alert severity="error" onClose={() => setError("")}>{error}</Alert>}
      <Alert severity={(track === "physical_therapy" ? checks.pain : checks.vitals) && checks.allergiesReviewed && checks.medsReviewed ? "success" : "info"}>
        {INTRO[track]}
        {" "}{track === "physical_therapy"
          ? checks.pain ? "Pain rated this visit." : "No pain rating this visit yet."
          : checks.vitals ? `${checks.vitals} vital${checks.vitals === 1 ? "" : "s"} recorded this visit.` : "No vitals recorded this visit yet."}
      </Alert>

      <VitalsPanel patient={p} onChange={onChange} intro="" />

      <Paper sx={card}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap", mb: 1.5 }}>
          <Typography component="h2" variant="h6" sx={{ ...titleSx, flex: 1 }}>Allergies</Typography>
          <Reviewed at={visit?.allergiesReviewedAt} by={visit?.allergiesReviewedByName} />
        </Box>
        {p.allergies.length === 0 ? (
          <Typography variant="body2" sx={{ mb: 1.5 }}>No known allergies documented. Confirm that with the patient.</Typography>
        ) : (
          <Stack component="ul" spacing={0.5} sx={{ m: 0, pl: 2.5, mb: 1.5 }}>
            {p.allergies.map((item) => (
              <Typography component="li" variant="body2" key={item.id ?? item.substance}>
                <strong>{item.substance}</strong>{item.reaction ? ` (${item.reaction})` : ""}
                {item.category && item.category !== "medication" ? ` · ${item.category}` : ""}
                {editAllergies && item.id && (
                  <Button size="small" color="error" sx={{ ml: 1 }} onClick={async () => {
                    try { onChange(await removeAllergy(activeRole, p.id, item.id!)); } catch (e) { setError((e as Error).message); }
                  }} aria-label={`Mark ${item.substance} entered in error`}>Entered in error</Button>
                )}
              </Typography>
            ))}
          </Stack>
        )}
        {editAllergies && (
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mb: 1.5 }}>
            <TextField size="small" label="New allergy" value={allergy.substance} onChange={(e) => setAllergy({ ...allergy, substance: e.target.value })} />
            <TextField size="small" label="Reaction" value={allergy.reaction} onChange={(e) => setAllergy({ ...allergy, reaction: e.target.value })} />
            <TextField select size="small" label="Category" value={allergy.category} onChange={(e) => setAllergy({ ...allergy, category: e.target.value as AllergyCategory })}>
              {CATEGORIES.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
            </TextField>
            <Button variant="outlined" disabled={!allergy.substance.trim()} onClick={async () => {
              try {
                onChange(await addAllergy(activeRole, p.id, { ...allergy, substance: allergy.substance.trim() }));
                setAllergy({ substance: "", category: "medication", reaction: "" });
              } catch (e) { setError((e as Error).message); }
            }}>Add allergy</Button>
          </Stack>
        )}
        {canAct && (
          <Button variant={visit?.allergiesReviewedAt ? "text" : "contained"} color={visit?.allergiesReviewedAt ? "primary" : "secondary"} disabled={busy} onClick={() => review("allergies")}>
            {visit?.allergiesReviewedAt ? "Mark reviewed again" : "Mark allergies reviewed"}
          </Button>
        )}
      </Paper>

      {track === "pharmacy" ? (
        <>
          <MedicationHistoryPanel patient={p} visit={visit} canAct={canAct} onChange={onChange} />
          <Accordion disableGutters elevation={0} sx={{ "&:before": { display: "none" }, border: `1px solid ${utep.lineSoft}`, borderRadius: "16px !important" }}>
            <AccordionSummary expandIcon={<ExpandMoreRounded />}>
              <Typography variant="subtitle2">Update the medication list: add OTC products and supplements, submit fills</Typography>
            </AccordionSummary>
            <AccordionDetails>
              <MedicationsTab patient={p} onChange={onChange} />
            </AccordionDetails>
          </Accordion>
        </>
      ) : (
      <Paper sx={card}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap", mb: 1.5 }}>
          <Typography component="h2" variant="h6" sx={{ ...titleSx, flex: 1 }}>Medications</Typography>
          <Reviewed at={visit?.medsReviewedAt} by={visit?.medsReviewedByName} />
        </Box>
        {activeMeds.length === 0 ? (
          <Typography variant="body2" sx={{ mb: 1.5 }}>No active medications. Ask about over-the-counter products and supplements too.</Typography>
        ) : (
          <Stack component="ul" spacing={0.5} sx={{ m: 0, pl: 2.5, mb: 1.5 }}>
            {activeMeds.map((m) => (
              <Typography component="li" variant="body2" key={m.id}>
                <strong>{m.name}</strong> {[m.dose, m.route, m.frequency].filter(Boolean).join(" · ")}
                {m.adherence ? ` · adherence: ${m.adherence}` : ""}
              </Typography>
            ))}
          </Stack>
        )}
        {canAct && (
          <Button variant={visit?.medsReviewedAt ? "text" : "contained"} color={visit?.medsReviewedAt ? "primary" : "secondary"} disabled={busy} onClick={() => review("medications")}>
            {visit?.medsReviewedAt ? "Mark reviewed again" : "Mark medications reviewed"}
          </Button>
        )}
        <Accordion disableGutters elevation={0} sx={{ mt: 1.5, "&:before": { display: "none" }, border: `1px solid ${utep.lineSoft}`, borderRadius: 1 }}>
          <AccordionSummary expandIcon={<ExpandMoreRounded />}>
            <Typography variant="subtitle2">Update the medication list</Typography>
          </AccordionSummary>
          <AccordionDetails>
            <MedicationsTab patient={p} onChange={onChange} />
          </AccordionDetails>
        </Accordion>
      </Paper>
      )}
    </Stack>
  );
}
