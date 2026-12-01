import { Box, ButtonBase, Typography } from "@mui/material";
import CheckRounded from "@mui/icons-material/CheckRounded";
import HourglassTopRounded from "@mui/icons-material/HourglassTopRounded";
import PriorityHighRounded from "@mui/icons-material/PriorityHighRounded";
import type { OfficeStep, OfficeStepId, StepState } from "./officeVisit";
import { utep } from "../../theme/tokens";
import { visuallyHidden } from "../../utils/visuallyHidden";

const TONE: Record<StepState, { dot: string; dotInk: string; ink: string; word: string }> = {
  done: { dot: "#0D652D", dotInk: "#fff", ink: utep.ink, word: "Done" },
  current: { dot: utep.orange, dotInk: utep.navy, ink: utep.navy, word: "Up next" },
  waiting: { dot: "#8A5A00", dotInk: "#fff", ink: utep.ink, word: "Waiting" },
  attention: { dot: utep.alert, dotInk: "#fff", ink: utep.alert, word: "Needs attention" },
  todo: { dot: utep.lineSoft, dotInk: utep.ink2, ink: utep.ink2, word: "Not started" },
};

function Dot({ state, index }: { state: StepState; index: number }) {
  const tone = TONE[state];
  return (
    <Box
      aria-hidden
      sx={{
        width: 26, height: 26, borderRadius: "50%", flexShrink: 0,
        display: "grid", placeItems: "center",
        bgcolor: tone.dot, color: tone.dotInk, fontSize: 12, fontWeight: 800,
      }}
    >
      {state === "done" ? <CheckRounded sx={{ fontSize: 16 }} />
        : state === "waiting" ? <HourglassTopRounded sx={{ fontSize: 15 }} />
          : state === "attention" ? <PriorityHighRounded sx={{ fontSize: 16 }} />
            : index + 1}
    </Box>
  );
}

/**
 * The visit's steps, top to bottom. Each one is a button that opens that step; the state word and summary
 * are part of the button's name so a screen reader hears "Rooming, done: 2 vitals · allergies and meds reviewed".
 */
export default function VisitRail({
  steps, selected, onSelect,
}: { steps: OfficeStep[]; selected: OfficeStepId; onSelect: (id: OfficeStepId) => void }) {
  return (
    <Box component="nav" aria-label="Visit steps">
      <Box
        component="ol"
        sx={{
          listStyle: "none", m: 0, p: 0,
          display: "flex", flexDirection: { xs: "row", md: "column" }, gap: 0.5,
          overflowX: { xs: "auto", md: "visible" },
        }}
      >
        {steps.map((step, index) => {
          const tone = TONE[step.state];
          const active = step.id === selected;
          return (
            <Box component="li" key={step.id} sx={{ position: "relative", flex: { xs: "0 0 auto", md: "initial" } }}>
              {index < steps.length - 1 && (
                <Box
                  aria-hidden
                  sx={{
                    display: { xs: "none", md: "block" },
                    position: "absolute", left: 24, top: 40, bottom: -8, width: 2,
                    bgcolor: step.state === "done" ? "#A8D5B5" : utep.lineSoft,
                  }}
                />
              )}
              <ButtonBase
                onClick={() => onSelect(step.id)}
                aria-current={active ? "step" : undefined}
                sx={{
                  width: "100%", justifyContent: "flex-start", textAlign: "left",
                  display: "flex", alignItems: "flex-start", gap: 1.25,
                  px: 1.25, py: 1, borderRadius: 1.5,
                  bgcolor: active ? utep.orangeSoft : "transparent",
                  boxShadow: active ? `inset 3px 0 0 ${utep.orange}` : "none",
                  "&:hover": { bgcolor: active ? utep.orangeSoft : "rgba(14,34,80,0.04)" },
                  "&.Mui-focusVisible": { outline: `3px solid ${utep.orange}`, outlineOffset: 1 },
                }}
              >
                <Dot state={step.state} index={index} />
                <Box sx={{ minWidth: 0 }}>
                  <Typography component="span" sx={{ display: "block", fontWeight: 700, fontSize: 14.5, color: tone.ink, lineHeight: 1.3 }}>
                    {step.label}
                    {step.optional && (
                      <Typography component="span" sx={{ fontSize: 12, fontWeight: 600, color: utep.ink2, ml: 0.75 }}>
                        optional
                      </Typography>
                    )}
                  </Typography>
                  <Typography component="span" sx={{ display: "block", fontSize: 12.5, color: utep.ink2, lineHeight: 1.35 }}>
                    <Box component="span" sx={visuallyHidden}>
                      {tone.word}:{" "}
                    </Box>
                    {step.summary}
                  </Typography>
                </Box>
              </ButtonBase>
            </Box>
          );
        })}
      </Box>
    </Box>
  );
}
