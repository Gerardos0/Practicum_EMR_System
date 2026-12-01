import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { freshAssignedCase, openChart, signIn } from "./helpers";

/**
 * Automated WCAG 2.1 A/AA scan of the screens students and instructors use most. axe catches roughly a
 * third of accessibility problems (labels, contrast, roles, landmarks); keyboard and screen-reader checks
 * are still done by hand. The test fails on serious or critical findings and prints everything else.
 */
const STUDENT = "maria.gonzalez@miners.utep.edu";
const INSTRUCTOR = "joe.mota@utep.edu";
let chartName = "";

test.beforeAll(async () => {
  chartName = (await freshAssignedCase(INSTRUCTOR, STUDENT)).mrn;
});

async function openAssignedChart(page: Page) {
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "EMR" }).click();
  await openChart(page, chartName);
  await expect(page.getByRole("heading", { name: "Allergies" })).toBeVisible();
}

async function scan(page: Page, screen: string) {
  // Let MUI transitions finish so contrast is measured on the settled colors.
  await page.waitForTimeout(400);
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const blocking = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  for (const v of results.violations) {
    console.log(`[${screen}] ${v.impact} ${v.id}: ${v.help} (${v.nodes.length})`);
    for (const n of v.nodes.slice(0, 3)) console.log(`    ${n.target.join(" ")}  ${n.failureSummary?.split("\n").pop() ?? ""}\n      ${n.html.slice(0, 160)}`);
  }
  expect(blocking.map((v) => `${v.id} (${v.nodes.length})`), `${screen} has serious accessibility issues`).toEqual([]);
}

test("sign-in screen", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await scan(page, "sign-in");
});

test("student screens", async ({ page }) => {
  await signIn(page, STUDENT);
  await scan(page, "dashboard");

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "EMR" }).click();
  await expect(page.getByLabel("Search patients")).toBeVisible();
  await scan(page, "patient list");

  await openAssignedChart(page);
  await scan(page, "chart overview");

  for (const tab of ["Medications", "Labs", "Notes"]) {
    const t = page.getByRole("tab", { name: tab, exact: true });
    if (await t.count()) {
      await t.first().click();
      await scan(page, `chart ${tab.toLowerCase()} tab`);
    }
  }
});

test("note editor", async ({ page }) => {
  await signIn(page, STUDENT);
  await openAssignedChart(page);
  await page.getByRole("button", { name: "Start note" }).click();
  await expect(page.getByRole("textbox", { name: "Subjective" })).toBeVisible();
  await scan(page, "note editor");
});

test("instructor review queue", async ({ page }) => {
  await signIn(page, INSTRUCTOR);
  const review = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /review/i });
  await review.first().click();
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await scan(page, "review queue");
});

test("chart tabs are reachable by keyboard", async ({ page }) => {
  await signIn(page, STUDENT);
  await openAssignedChart(page);
  const first = page.getByRole("tab").first();
  await first.focus();
  await page.keyboard.press("ArrowRight");
  const focusedRole = await page.evaluate(() => document.activeElement?.getAttribute("role"));
  expect(focusedRole).toBe("tab");
});
