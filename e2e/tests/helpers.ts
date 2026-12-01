import { expect, request, type APIRequestContext, type Page } from "@playwright/test";

export const PASSWORD = process.env.E2E_PASSWORD ?? "practicum-demo";
export const API = (process.env.E2E_API_URL ?? "http://localhost:8000").replace(/\/$/, "") + "/api/v1";
export const COURSE = "PHAR 5320";

export async function apiLogin(email: string): Promise<{ api: APIRequestContext; userId: string }> {
  const anon = await request.newContext();
  const res = await anon.post(`${API}/auth/login`, { form: { username: email, password: PASSWORD } });
  expect(res.ok(), await res.text()).toBeTruthy();
  const body = await res.json();
  await anon.dispose();
  const api = await request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${body.access_token}` } });
  return { api, userId: body.user.id };
}

/** Give the student a fresh copy of the course's case so every run starts from the same chart. */
export async function freshAssignedCase(
  instructorEmail: string,
  studentEmail: string,
  { course = COURSE, lastName = "Chen" }: { course?: string; lastName?: string } = {},
): Promise<{ lastName: string; mrn: string }> {
  const { api } = await apiLogin(instructorEmail);
  const { userId: studentId } = await apiLogin(studentEmail);
  const courses = await (await api.get(`${API}/courses`)).json();
  const courseId = courses.find((c: { code: string }) => c.code === course).id;
  const cases = await (await api.get(`${API}/cases`, { params: { course_id: courseId, role: "instructor" } })).json();
  // Seeded teaching cases: Maya Chen (PHAR 5320, dysuria) and Andre Brooks (PHYT 6310, low back pain).
  const master = cases.find((c: { lastName: string }) => c.lastName === lastName) ?? cases[0];
  const rows = await (await api.get(`${API}/patients`, { params: { course_id: courseId, role: "instructor" } })).json();
  for (const row of rows) {
    if (row.patient.ownerId === studentId && row.patient.lastName === master.lastName) {
      await api.delete(`${API}/patients/${row.patient.id}`, { params: { role: "instructor" } });
    }
  }
  const assigned = await api.post(`${API}/patients`, {
    params: { course_id: courseId, role: "instructor" },
    data: { sourcePatientId: master.id, ownerId: studentId },
  });
  expect(assigned.ok(), await assigned.text()).toBeTruthy();
  const chart = await assigned.json();
  await api.dispose();
  return { lastName: chart.lastName, mrn: chart.mrn };
}

export async function signIn(page: Page, email: string, course = COURSE) {
  await page.goto("/");
  await page.getByLabel(/email or username/i).fill(email);
  await page.getByLabel(/^password/i).fill(PASSWORD);
  await page.getByRole("button", { name: /^sign in$/i }).click();
  await page.waitForURL(/select-course|dashboard|review|admin/);
  if (page.url().includes("select-course")) {
    await page.getByText(new RegExp(`^${course}:`)).click();
    await page.getByRole("button", { name: "Open course" }).click();
  }
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

export async function signOut(page: Page) {
  await page.getByRole("button", { name: "Sign out" }).first().click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
}

/** Search for a chart by its full MRN and open it, once the list has filtered to that search. */
export async function openChart(page: Page, mrn: string) {
  const box = page.getByLabel("Search patients");
  await box.fill(mrn);
  await box.press("Enter");
  await expect(page).toHaveURL(new RegExp(`[?&]q=${encodeURIComponent(mrn)}`));
  await page.getByRole("button", { name: "Open", exact: true }).first().click();
}
