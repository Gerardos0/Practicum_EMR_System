import type { Appointment, AppointmentStatus, Referral, ReferralStatus, Role } from "../types";
import { request } from "./client";

export async function listAppointments(patientId: string, role: Role): Promise<Appointment[]> {
  return request<Appointment[]>(`/patients/${patientId}/appointments`, { query: { role } });
}

export async function listReferrals(patientId: string, role: Role): Promise<Referral[]> {
  return request<Referral[]>(`/patients/${patientId}/referrals`, { query: { role } });
}

export async function createReferral(
  role: Role,
  input: Pick<Referral, "patientId" | "toDiscipline" | "reason" | "urgency">,
): Promise<Referral> {
  return request<Referral>(`/patients/${input.patientId}/referrals`, {
    method: "POST",
    query: { role },
    json: { toDiscipline: input.toDiscipline, reason: input.reason, urgency: input.urgency },
  });
}

export interface AppointmentInput {
  when: string;
  kind: string;
  withWhom: string;
  notes?: string;
}

export async function bookAppointment(role: Role, patientId: string, input: AppointmentInput): Promise<Appointment> {
  return request<Appointment>(`/patients/${patientId}/appointments`, { method: "POST", query: { role }, json: input });
}

export async function updateAppointment(
  role: Role,
  id: string,
  patch: Partial<AppointmentInput> & { status?: AppointmentStatus },
): Promise<Appointment> {
  return request<Appointment>(`/appointments/${id}`, { method: "PATCH", query: { role }, json: patch });
}

export async function listReferralQueue(courseId: string, role: Role): Promise<Referral[]> {
  return request<Referral[]>("/referrals", { query: { course_id: courseId, role } });
}

export async function respondToReferral(
  role: Role,
  id: string,
  status: Exclude<ReferralStatus, "sent">,
  note?: string,
): Promise<Referral> {
  return request<Referral>(`/referrals/${id}`, { method: "PATCH", query: { role }, json: { status, note } });
}
