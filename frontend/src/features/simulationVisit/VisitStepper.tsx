import { Box, Typography } from "@mui/material";
import CheckRounded from "@mui/icons-material/CheckRounded";
import type { VisitStep } from "../patients/simulation";
import { utep } from "../../theme/tokens";

export default function VisitStepper({ steps }: { steps: VisitStep[] }) {
  return (
    <Box
      component="ol"
      aria-label="Visit steps"
      sx={{
        listStyle: "none", m: 0, p: 0,
        display: "flex", flexWrap: "wrap", gap: 1,
      }}
    >
      {steps.map((step, index) => {
        const tone = step.done
          ? { bg: "#E6F4EA", ink: "#0D652D", border: "#A8D5B5" }
          : step.current
            ? { bg: utep.orangeSoft, ink: utep.navy, border: utep.orange }
            : { bg: "#fff", ink: utep.ink2, border: utep.lineSoft };
        return (
          <Box
            component="li"
            key={step.id}
            aria-current={step.current ? "step" : undefined}
            sx={{
              display: "flex", alignItems: "center", gap: 0.75,
              px: 1.25, py: 0.75, borderRadius: 1,
              bgcolor: tone.bg, color: tone.ink,
              border: `1px solid ${tone.border}`,
              fontWeight: step.current || step.done ? 700 : 600,
              fontSize: 13,
            }}
          >
            <Box
              aria-hidden
              sx={{
                width: 20, height: 20, borderRadius: "50%",
                display: "grid", placeItems: "center",
                bgcolor: step.done ? "#0D652D" : step.current ? utep.orange : utep.lineSoft,
                color: step.done || step.current ? "#fff" : utep.ink2,
                fontSize: 11, fontWeight: 800,
              }}
            >
              {step.done ? <CheckRounded sx={{ fontSize: 14 }} /> : index + 1}
            </Box>
            <Typography component="span" sx={{ fontSize: 13, fontWeight: "inherit", color: "inherit" }}>
              {step.label}
            </Typography>
          </Box>
        );
      })}
    </Box>
  );
}
