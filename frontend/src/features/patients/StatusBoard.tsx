import { Box, Button, Paper } from "@mui/material";
import { useNavigate, useSearchParams } from "react-router-dom";
import type { PatientRow } from "../../api/patients";
import { useSession } from "../auth/useSession";
import { can } from "../../utils/permissions";
import CountTabs from "../../components/CountTabs";
import EmptyState from "../../components/EmptyState";
import { boardLists, pickList, type WorkScope } from "./boardLists";
import TrackerRow from "./TrackerRow";
import { patientChartPath } from "./simulation";
import { simulation } from "../../theme/tokens";

interface Props {
  rows: PatientRow[];
  query: string;
  onAssign: () => void;
  onReset: (row: PatientRow) => void;
  onUnassign: (row: PatientRow) => void;
  /** Class work or simulation. The two never share a list. */
  scope?: WorkScope;
}

export default function StatusBoard({ rows, query, onAssign, onReset, onUnassign, scope = "class" }: Props) {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { user, activeRole } = useSession();
  const isStudent = activeRole === "student";
  const canAssign = can(activeRole, "patient:create");
  const canReset = can(activeRole, "patient:reset_practice");

  // Assigning cases is class work. Simulations start from Cases.
  const showAssign = canAssign && scope === "class";
  const lists = boardLists(rows, scope, isStudent, user.id);
  const current = pickList(lists, params.get("list"));

  const select = (id: string) => {
    const next = new URLSearchParams(params);
    next.set("list", id);
    setParams(next, { replace: true });
  };

  return (
    <Paper sx={{ overflow: "hidden", borderRadius: "16px", ...(scope === "simulation" && { border: `2px solid ${simulation.red}` }) }}>
      <CountTabs
        ariaLabel={scope === "simulation" ? "Simulation lists" : "Clinic lists"}
        idPrefix="tracker-tab"
        panelId="tracker-panel"
        value={current.id}
        onChange={(id) => select(id)}
        tabs={lists.map((list) => ({ id: list.id, label: list.label, count: list.rows.length }))}
        action={showAssign ? (
          <Button size="small" variant="contained" color="secondary" onClick={onAssign}>
            Assign case
          </Button>
        ) : undefined}
      />

      <Box
        role="tabpanel"
        id="tracker-panel"
        aria-labelledby={`tracker-tab-${current.id}`}
        sx={{ bgcolor: "#fff" }}
      >
        {current.rows.length === 0 ? (
          <Box sx={{ px: 2, py: 2.5 }}>
            <EmptyState
              title={query ? "No patients match that search" : current.emptyTitle}
              action={!query && showAssign ? <Button variant="contained" onClick={onAssign}>Assign case</Button> : undefined}
            >
              {query ? "Try a last name, a date of birth, or the full MRN." : current.emptyBody}
            </EmptyState>
          </Box>
        ) : (
          <Box component="ul" aria-label={current.label} sx={{ listStyle: "none", m: 0, p: 0, containerType: "inline-size" }}>
            {current.rows.map((row) => (
              <TrackerRow
                key={row.patient.id}
                row={row}
                isStudent={isStudent}
                userId={user.id}
                canAssign={canAssign}
                canReset={canReset}
                onOpen={() => navigate(patientChartPath(row.patient))}
                onReset={() => onReset(row)}
                onUnassign={() => onUnassign(row)}
              />
            ))}
          </Box>
        )}
      </Box>
    </Paper>
  );
}
