import type { ClinicalNote, CptSelection, Discipline, IcdCode, Patient, Role } from "../types";
import { request } from "./client";

export async function listNotesForPatient(role: Role, patientId: string): Promise<ClinicalNote[]> {
  return request<ClinicalNote[]>(`/patients/${patientId}/notes`, { query: { role } });
}

export function suggestSection(role: Role, noteId: string, sectionId: string): Promise<{ sectionId: string; suggestion: string }> {
  return request(`/notes/${noteId}/suggest`, { method: "POST", query: { role }, json: { sectionId } });
}

export function checkInsertedDose(
  role: Role, noteId: string, text: string, acknowledgedFlags: string[] = [],
): Promise<{ flags: { code: string; message: string }[]; blocked: boolean; needsAcknowledgement: boolean }> {
  return request(`/notes/${noteId}/dose-check`, {
    method: "POST",
    query: { role },
    json: { text, acknowledgedFlags },
  });
}

export async function getNote(role: Role, id: string): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}`, { query: { role } });
}

export async function createDraft(
  discipline: Discipline, patient: Patient, templateId: string, role: Role, kind: "visit" | "clarification" = "visit",
): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/patients/${patient.id}/notes`, {
    method: "POST",
    query: { role },
    json: { templateId, discipline, kind },
  });
}

export interface DraftPatch {
  templateId?: string;
  content?: Record<string, string>;
  diagnoses?: IcdCode[];
  cptCodes?: CptSelection[];
  routedToId?: string;
}

export async function saveDraft(id: string, expectedVersion: number, patch: DraftPatch, role: Role): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}`, {
    method: "PATCH",
    query: { role },
    json: { expectedVersion, ...patch },
  });
}

export async function signNote(id: string, expectedVersion: number, role: Role): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/sign`, {
    method: "POST",
    query: { role },
    json: { expectedVersion },
  });
}

export async function cosignNote(role: Role, id: string, comment?: string): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/cosign`, {
    method: "POST",
    query: { role },
    json: { comment: comment ?? "" },
  });
}

export async function returnNote(role: Role, id: string, comment: string): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/return`, {
    method: "POST",
    query: { role },
    json: { comment },
  });
}

export async function commentOnNote(
  role: Role, id: string, body: { sectionId?: string; body: string },
): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/comments`, { method: "POST", query: { role }, json: body });
}

/** Instructor correction: saved as an addendum under the instructor's name. The student's text stays as signed. */
export async function addCorrection(role: Role, id: string, body: string): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/corrections`, { method: "POST", query: { role }, json: { body } });
}

export async function saveScores(
  role: Role,
  id: string,
  scores: { criteria: { id: string; score?: number | null; feedback: string; maxPoints?: number | null }[]; overallFeedback: string },
): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/scores`, { method: "PUT", query: { role }, json: scores });
}

export async function addAddendum(id: string, body: string, role: Role): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/notes/${id}/addenda`, {
    method: "POST",
    query: { role },
    json: { body },
  });
}

export interface QueueItem {
  note: ClinicalNote;
  patient: Patient;
}

export type ReviewScope = "mine" | "all";

export async function listReviewQueue(courseId: string, role: Role, scope: ReviewScope = "mine"): Promise<QueueItem[]> {
  return request<QueueItem[]>("/review-queue", { query: { course_id: courseId, role, scope } });
}

export interface GradeCriterion {
  id: string;
  label: string;
  score?: number | null;
  maxPoints?: number | null;
  feedback?: string;
}

/** Where an assignment stands, from the student's side. */
export type GradeStatus = "not_started" | "draft" | "signed" | "pending_review" | "returned" | "cosigned";

/** One gradebook row: an assigned chart or simulation and the student's latest note on it. */
export interface MyGrade {
  /** The latest note. Missing when the student has not started the assignment. */
  note?: ClinicalNote | null;
  patientId: string;
  patientName: string;
  patientMrn: string;
  mode: "assessment" | "simulation";
  status: GradeStatus;
  visitType?: string | null;
  reason?: string | null;
  assignedAt?: string | null;
  /** Points on the rubric for this assignment. Known before grading. */
  pointsPossible?: number | null;
  /** True once the instructor co-signs. Scores are only sent after release. */
  released: boolean;
  total?: number | null;
  maxTotal?: number | null;
  overallFeedback?: string | null;
  criteria: GradeCriterion[];
}

export async function listMyGrades(role: Role, courseId: string): Promise<MyGrade[]> {
  const rows = await request<MyGrade[]>("/my-grades", { query: { role, course_id: courseId } });
  // An API from before the gradebook sends only note rows. Fill the newer fields from the note,
  // so this page works whichever side deploys first.
  return rows.map((row) => ({
    ...row,
    patientId: row.patientId || row.note?.patientId || "",
    status: row.status ?? row.note?.status ?? "not_started",
    mode: row.mode ?? (row.note?.mode === "simulation" ? "simulation" : "assessment"),
    criteria: row.criteria ?? [],
  }));
}
