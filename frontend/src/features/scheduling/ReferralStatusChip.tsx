import { Chip } from "@mui/material";
import type { ReferralStatus } from "../../types";

const LABEL: Record<ReferralStatus, string> = {
  sent: "Sent",
  accepted: "Accepted",
  scheduled: "Scheduled",
  completed: "Completed",
  declined: "Declined",
};

const COLOR: Record<ReferralStatus, "default" | "info" | "success" | "warning"> = {
  sent: "warning",
  accepted: "info",
  scheduled: "info",
  completed: "success",
  declined: "default",
};

export default function ReferralStatusChip({ status }: { status?: ReferralStatus }) {
  const value = status ?? "sent";
  return <Chip size="small" variant="outlined" color={COLOR[value]} label={LABEL[value]} />;
}
