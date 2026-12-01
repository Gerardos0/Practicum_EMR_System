import { Box, LinearProgress } from "@mui/material";

/** Shown for the moment a screen's code is loading. Keeps the layout steady. */
export default function RouteFallback() {
  return (
    <Box role="status" aria-label="Loading page" sx={{ width: "100%" }}>
      <LinearProgress />
    </Box>
  );
}
