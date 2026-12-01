import { useState } from "react";
import { Box, Button, Chip, Stack, TextField, Typography } from "@mui/material";
import type { Addendum } from "../../../types";
import { formatDateTime } from "../../../utils/format";

interface Props {
  items: Addendum[];
  onAdd?: (body: string) => Promise<void>;
  /** "correction" when an instructor is writing. */
  mode?: "addendum" | "correction";
}

export default function Addenda({ items, onAdd, mode = "addendum" }: Props) {
  const correcting = mode === "correction";
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <Box>
      <Typography component="h3" variant="h6" sx={{ mb: 1 }}>Addenda and corrections</Typography>
      {items.length === 0 && <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>None.</Typography>}
      <Stack spacing={1.5} sx={{ mb: 2 }}>
        {items.map((a) => (
          <Box key={a.id}>
            <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
              <Typography variant="caption" color="text.secondary">{a.authorName}, {formatDateTime(a.createdAt)}</Typography>
              {a.byInstructor && <Chip size="small" color="secondary" variant="outlined" label="Instructor correction" />}
            </Stack>
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{a.body}</Typography>
          </Box>
        ))}
      </Stack>
      {onAdd && (
        <Stack spacing={1} sx={{ alignItems: "flex-start" }}>
          <TextField
            label={correcting ? "New correction" : "New addendum"} multiline minRows={2} fullWidth value={body} onChange={(e) => setBody(e.target.value)}
            helperText={correcting
              ? "Your correction is attached under your name. The student's signed text does not change."
              : "Use an addendum to correct or add to a signed note. The original stays as signed."}
          />
          <Button
            variant="outlined" disabled={busy || body.trim().length === 0}
            onClick={async () => { setBusy(true); await onAdd(body); setBody(""); setBusy(false); }}
          >
            {correcting ? "Add correction" : "Add addendum"}
          </Button>
        </Stack>
      )}
    </Box>
  );
}
