import { useChartTrack } from "../discipline/track";

/** True when the current course uses the pharmacy chart (orders, medication history, monitoring). */
export function usePharmacyCourse(): boolean {
  return useChartTrack() === "pharmacy";
}
