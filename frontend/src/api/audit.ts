import type { AuditEntry, Role } from "../types";
import { request } from "./client";

/** Newest first, one page at a time. Pass the last entry's id as `before` to load older events. */
export const AUDIT_PAGE_SIZE = 200;

export async function listAudit(
  courseId: string | undefined, role: Role, patientId?: string, before?: string,
): Promise<AuditEntry[]> {
  return request<AuditEntry[]>("/audit", {
    query: { course_id: courseId, role, patient_id: patientId, before, limit: AUDIT_PAGE_SIZE },
  });
}
