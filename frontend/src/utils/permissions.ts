import type { Role, User } from "../types";

export function courseIdsForRole(user: User, role: Role): string[] {
  return [...new Set(user.roles.filter((assignment) => assignment.role === role).flatMap((assignment) => assignment.courseIds))];
}

export function uniqueRoles(user: User): Role[] {
  return [...new Set(user.roles.map((assignment) => assignment.role))];
}

export type Action =
  | "patient:create"
  | "patient:update_status"
  | "patient:reset_practice"
  | "encounter:advance"
  | "note:author"
  | "note:cosign"
  | "note:view_sensitive"
  | "referral:create"
  | "roster:import"
  | "audit:view"
  | "instructor:remove"
  | "course:create"
  | "course:manage_status"
  | "course:manage_access"
  | "user:manage_access"
  | "report:run"
  | "report:export_teaching"
  | "case:author"
  | "instructor:manage"
  | "portal:view"
  | "portal:edit";

/**
 * The permission matrix lives on the server (services/access.py ROLE_PERMISSIONS) and arrives with the
 * signed-in user. The auth provider loads it here, so components can keep calling can(role, action).
 */
let matrix: Partial<Record<Role, Set<string>>> = {};

export function loadPermissions(user: User | null | undefined): void {
  const next: Partial<Record<Role, Set<string>>> = {};
  for (const assignment of user?.roles ?? []) {
    const set = next[assignment.role] ?? new Set<string>();
    for (const permission of assignment.permissions ?? []) set.add(permission);
    next[assignment.role] = set;
  }
  matrix = next;
}

/** A session saved before the API sent permissions can't answer can(); it needs a fresh sign-in. */
export function hasPermissionData(user: User | null | undefined): boolean {
  return Boolean(user?.roles.length) && user!.roles.every((assignment) => Array.isArray(assignment.permissions));
}

export function can(role: Role, action: Action): boolean {
  return matrix[role]?.has(action) ?? false;
}

export function homePathFor(role: Role): string {
  switch (role) {
    case "student":
    case "instructor":
    case "course_coordinator":
      return "/dashboard";
    case "admin":
      return "/admin";
    case "patient":
      return "/portal";
    default:
      return "/patients";
  }
}
