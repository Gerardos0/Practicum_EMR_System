import type { QueueItem } from "../../api/notes";

/** A review-queue note written on a simulation patient. These live on the Simulation page. */
export function isSimulationNote(item: QueueItem): boolean {
  return item.note.mode === "simulation" || item.patient.mode === "simulation";
}
