import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { freshAssignedCase, openChart, signIn } from "./helpers";

/**
 * Physical therapy runs a different visit from pharmacy: intake (pain, allergies, medications), tests and
 * measures, goals and plan of care, treatment with minutes, then the daily note filled from the flowsheet.
 */
const STUDENT = "bucky.barnes@miners.utep.edu";
const INSTRUCTOR = "gerardo.sillas@utep.edu";
const COURSE = "PHYT 6310";

const rail = (page: Page) => page.getByRole("navigation", { name: "Visit steps" });
const railStep = (page: Page, name: string) => rail(page).getByRole("button", { name: new RegExp(`^${name}`) });
const footer = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

test("PT student runs an evaluation visit from the PT flowsheet", async ({ page }) => {
  const chart = await freshAssignedCase(INSTRUCTOR, STUDENT, { course: COURSE, lastName: "Brooks" });

  await test.step("the PT chart has a rehab flowsheet and PT visit steps", async () => {
    await signIn(page, STUDENT, COURSE);
    await openChart(page, chart.mrn);
    await expect(page.getByRole("tab", { name: "Rehab flowsheet" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Enter orders" })).toHaveCount(0);
    await page.getByRole("region", { name: "Visit progress" }).getByRole("link", { name: "Start visit" }).click();
    for (const step of ["Check in", "Intake", "Tests & measures", "Goals & plan of care", "Treatment", "Note", "Sign & route", "Checkout"]) {
      await expect(railStep(page, step)).toBeVisible();
    }
    await expect(railStep(page, "Orders")).toHaveCount(0);
  });

  await test.step("intake: pain rating, allergies, medications", async () => {
    await footer(page, "Check in").click();
    await expect(footer(page, "Finish intake")).toBeDisabled();
    await page.getByRole("combobox", { name: "Label" }).fill("Pain");
    await page.getByLabel("Value", { exact: true }).fill("6/10");
    await page.getByRole("button", { name: "Add vital" }).click();
    await page.getByRole("button", { name: "Mark allergies reviewed" }).click();
    await page.getByRole("button", { name: "Mark medications reviewed" }).click();
    await footer(page, "Finish intake").click();
    await expect(railStep(page, "Intake")).toContainText("Done");
  });

  await test.step("tests and measures", async () => {
    await footer(page, "Start visit").click();
    const form = page.getByRole("group", { name: "Record a measure" });
    await form.getByRole("combobox", { name: "Kind of measure" }).click();
    await page.getByRole("option", { name: "Special test" }).click();
    await form.getByRole("combobox", { name: "Test or measure" }).fill("Straight leg raise");
    await form.getByRole("combobox", { name: "Side" }).click();
    await page.getByRole("option", { name: "Right", exact: true }).click();
    await form.getByLabel("Result").fill("Positive at 45 deg, reproduces buttock pain");
    await form.getByRole("button", { name: "Record" }).click();
    await expect(page.getByRole("table", { name: "Measures" }).getByText("Straight leg raise")).toBeVisible();

    await form.getByRole("combobox", { name: "Kind of measure" }).click();
    await page.getByRole("option", { name: "Outcome measure" }).click();
    await form.getByRole("combobox", { name: "Test or measure" }).fill("Oswestry Disability Index (ODI)");
    await form.getByLabel("Result").fill("42");
    await form.getByRole("button", { name: "Record" }).click();
    await expect(railStep(page, "Tests & measures")).toContainText("2 recorded this visit");
  });

  await test.step("goals and plan of care", async () => {
    await footer(page, "Continue: Goals & plan of care").click();
    const goal = page.getByRole("group", { name: "Add a goal" });
    await goal.getByLabel("Goal").fill("Patient will sit 60 minutes at work with pain 2/10 or less in 4 weeks");
    await goal.getByLabel("Baseline").fill("Sits 15 minutes, pain 6/10");
    await goal.getByRole("button", { name: "Add goal" }).click();
    await expect(page.getByText("Sits 15 minutes, pain 6/10", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Write plan of care" }).click();
    const plan = page.getByRole("group", { name: "Plan of care" });
    await plan.getByLabel("Planned interventions").fill("Therapeutic exercise, manual therapy, home exercise program");
    await plan.getByRole("button", { name: "Save plan of care" }).click();
    await expect(railStep(page, "Goals & plan of care")).toContainText("Done");
  });

  await test.step("treatment with minutes and timed units", async () => {
    await footer(page, "Continue: Treatment").click();
    const form = page.getByRole("group", { name: "Record treatment" });
    await form.getByLabel("What you did").fill("Prone press-ups 2x10, bridging 2x15");
    await form.getByLabel("Minutes").fill("23");
    await form.getByRole("button", { name: "Add treatment" }).click();
    await expect(page.getByText("23 min total · 23 timed min · 2 timed units")).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const blocking = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(blocking.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
  });

  await test.step("the daily note fills from the flowsheet", async () => {
    await footer(page, "Continue: Note").click();
    await footer(page, "Start note").click();
    await page.getByRole("button", { name: "Fill from chart" }).nth(1).click();
    await expect(page.getByRole("textbox", { name: "Measures" })).toHaveValue(/Straight leg raise: Positive at 45 deg/);
    await expect(page.getByRole("textbox", { name: "Interventions performed" })).toHaveValue(/Prone press-ups 2x10, bridging 2x15 \(23 min\)/);
  });
});
