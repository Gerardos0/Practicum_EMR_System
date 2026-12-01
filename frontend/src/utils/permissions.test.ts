import { describe, expect, it } from "vitest";
import type { User } from "../types";
import { can, hasPermissionData, loadPermissions } from "./permissions";

const user = (permissions?: string[]): User => ({
  id: "u1", fullName: "Sam Torres", email: "sam@x.edu",
  roles: [{ role: "student", courseIds: ["c1"], ...(permissions ? { permissions } : {}) }],
} as unknown as User);

describe("permissions come from the signed-in user", () => {
  it("answers can() from what the API sent", () => {
    loadPermissions(user(["note:author", "encounter:advance"]));
    expect(can("student", "note:author")).toBe(true);
    expect(can("student", "note:cosign")).toBe(false);
    expect(can("instructor", "note:cosign")).toBe(false);
  });

  it("denies everything after sign-out", () => {
    loadPermissions(null);
    expect(can("student", "note:author")).toBe(false);
  });

  it("treats a session saved without permissions as needing a fresh sign-in", () => {
    expect(hasPermissionData(user())).toBe(false);
    expect(hasPermissionData(user([]))).toBe(true);
  });
});
