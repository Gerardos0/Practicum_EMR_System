import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { request, withFreshReads, writeSession } from "./client";

const session = {
  user: { id: "u1" } as never,
  activeRole: "student" as const,
  courseId: "c1",
  accessToken: "header.eyJleHAiOjQxMDI0NDQ4MDB9.sig",
  mustChangePassword: false,
};

function okJson(body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
}

describe("request read sharing", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    writeSession(null, false);
    writeSession(session, false);
    fetchMock = vi.fn((input: RequestInfo | URL) => okJson({ url: String(input) }));
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("makes one call for two identical reads that overlap", async () => {
    const [a, b] = await Promise.all([request("/charts/1"), request("/charts/1")]);
    expect(a).toEqual(b);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("does not reuse a finished chart read", async () => {
    await request("/charts/1");
    await request("/charts/1");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("reuses a finished list read until something changes", async () => {
    await request("/patients", { query: { course_id: "c1", role: "student" } });
    await request("/patients", { query: { course_id: "c1", role: "student" } });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await request("/notes/1/sign", { method: "POST", json: {} });
    await request("/patients", { query: { course_id: "c1", role: "student" } });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("asks the server again on a fresh read", async () => {
    await request("/my-grades", { query: { role: "student", course_id: "c1" } });
    await withFreshReads(() => request("/my-grades", { query: { role: "student", course_id: "c1" } }));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("forgets list reads when the course changes", async () => {
    await request("/patients", { query: { course_id: "c1", role: "student" } });
    writeSession({ ...session, courseId: "c2" }, false);
    writeSession(session, false);
    await request("/patients", { query: { course_id: "c1", role: "student" } });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
