import { Box, Chip, Typography } from "@mui/material";
import type { SxProps, Theme } from "@mui/material";
import { simulation } from "../theme/tokens";

export const SIMULATION_LABEL = "SIMULATION MODE";

/** Small red pill for rows, cards and headers that belong to a simulation. */
export function SimulationBadge({ label = "Simulation", sx }: { label?: string; sx?: SxProps<Theme> }) {
  return (
    <Chip
      size="small"
      label={label}
      data-testid="simulation-badge"
      sx={[
        {
          bgcolor: simulation.red, color: "#fff", fontWeight: 800,
          letterSpacing: 0.4, textTransform: "uppercase", fontSize: 11, height: 22,
        },
        ...(Array.isArray(sx) ? sx : [sx]),
      ]}
    />
  );
}

/** Full-width red banner shown at the top of simulation screens. */
export function SimulationBanner({ detail, sx }: { detail?: string; sx?: SxProps<Theme> }) {
  return (
    <Box
      role="status"
      aria-label={SIMULATION_LABEL}
      data-testid="simulation-banner"
      sx={[
        {
          display: "flex", alignItems: "center", justifyContent: "center", gap: 1, flexWrap: "wrap",
          px: 2, py: 0.75, bgcolor: simulation.red, color: "#fff", textAlign: "center",
        },
        ...(Array.isArray(sx) ? sx : [sx]),
      ]}
    >
      <Typography component="span" sx={{ fontWeight: 900, letterSpacing: 1.5, fontSize: 13 }}>
        {SIMULATION_LABEL}
      </Typography>
      {detail && (
        <Typography component="span" sx={{ fontSize: 13, fontWeight: 600, opacity: 0.95 }}>
          {detail}
        </Typography>
      )}
    </Box>
  );
}
