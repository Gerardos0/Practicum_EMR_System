import { useState } from "react";
import {
  Alert, Box, Button, Chip, LinearProgress, Paper, Table, TableBody, TableCell, TableHead, TableRow, Typography,
} from "@mui/material";
import { listAllSimRooms, setSimRoomArchived } from "../../api/simLab";
import { useAsync } from "../../utils/useAsync";
import { formatDate } from "../../utils/format";

/** Archive a Sim Center room that is no longer used. Past check-ins keep their room; new check-ins can't pick it. */
export default function SimRoomsAdmin() {
  const rooms = useAsync(() => listAllSimRooms(), []);
  const [error, setError] = useState("");

  return (
    <Paper sx={{ borderRadius: "16px", overflow: "hidden" }}>
      {rooms.loading && <LinearProgress aria-label="Loading rooms" />}
      <Box sx={{ px: 2.5, pt: 2 }}>
        <Typography component="h2" variant="h6">Sim Center rooms</Typography>
        <Typography variant="body2" color="text.secondary">
          Archived rooms stay in past check-ins but can't be picked for new ones. Restore a room to use it again.
        </Typography>
      </Box>
      {error && <Alert severity="error" sx={{ m: 2 }} onClose={() => setError("")}>{error}</Alert>}
      {rooms.error && <Alert severity="error" sx={{ m: 2 }}>{rooms.error.message}</Alert>}
      <Box sx={{ overflowX: "auto", p: 1 }}>
        <Table size="small" aria-label="Sim Center rooms">
          <TableHead>
            <TableRow>
              <TableCell>Room</TableCell>
              <TableCell>Type</TableCell>
              <TableCell>Beds</TableCell>
              <TableCell>Status</TableCell>
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {(rooms.data ?? []).map((room) => (
              <TableRow key={room.id}>
                <TableCell>{room.number} · {room.label}</TableCell>
                <TableCell sx={{ textTransform: "capitalize" }}>{room.kind.replace("_", " ")}</TableCell>
                <TableCell>{room.bedCount}</TableCell>
                <TableCell>
                  {room.archivedAt
                    ? <Chip size="small" variant="outlined" label={`Archived ${formatDate(room.archivedAt)}`} />
                    : <Chip size="small" color="success" variant="outlined" label="In use" />}
                </TableCell>
                <TableCell align="right">
                  <Button
                    size="small"
                    onClick={async () => {
                      setError("");
                      try {
                        await setSimRoomArchived(room.id, !room.archivedAt);
                        rooms.reload();
                      } catch (e) {
                        setError((e as Error).message);
                      }
                    }}
                  >
                    {room.archivedAt ? "Restore" : "Archive"}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Box>
    </Paper>
  );
}
