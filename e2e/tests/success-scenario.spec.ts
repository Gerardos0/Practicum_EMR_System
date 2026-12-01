import { expect, test } from "@playwright/test";
import { freshAssignedCase, openChart, signIn, signOut } from "./helpers";

/**
 * Week 0 success scenario: a student signs in under their course role, finds the assigned patient,
 * reads the overview, records vitals, writes a note with the discipline template, and submits it to an
 * instructor. The instructor finds it in their review queue and sees the student's actions in the audit trail.
 */
const STUDENT = "maria.gonzalez@miners.utep.edu";
const STUDENT_NAME = "Maria Gonzalez";
const INSTRUCTOR = "joe.mota@utep.edu";
const INSTRUCTOR_NAME = "Joe Mota";

test("student charts a visit and an instructor reviews it", async ({ page }) => {
  const chart = await freshAssignedCase(INSTRUCTOR, STUDENT);

  await test.step("student finds the assigned patient", async () => {
    await signIn(page, STUDENT);
    await openChart(page, chart.mrn);
    await expect(page.getByRole("heading", { level: 1, name: new RegExp(chart.lastName) }).first()).toBeVisible();
    await expect(page.getByText(chart.mrn).first()).toBeVisible();
  });

  await test.step("overview shows the key chart information", async () => {
    await expect(page.getByRole("heading", { name: "Allergies" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Current vitals" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Diagnoses" })).toBeVisible();
  });

  await test.step("student checks the patient in and records vitals", async () => {
    await page.getByRole("button", { name: "Check in" }).click();
    await expect(page.getByRole("button", { name: /room patient/i })).toBeVisible();
    await page.getByRole("combobox", { name: "Label" }).fill("BP");
    await page.getByLabel("Value", { exact: true }).fill("142/88");
    await page.getByRole("button", { name: "Add", exact: true }).first().click();
    await expect(page.getByText("142/88").first()).toBeVisible();
  });

  await test.step("student writes the note and submits it for co-signature", async () => {
    await page.getByRole("button", { name: "Start note" }).click();
    await expect(page.getByRole("heading", { name: /SOAP note/ })).toBeVisible();
    await page.getByRole("textbox", { name: "Subjective" }).fill("Burning with urination for two days. Drinks little water.");
    await page.getByRole("textbox", { name: "Assessment" }).fill("Uncomplicated cystitis. Sulfa allergy rules out TMP-SMX.");
    await page.getByRole("textbox", { name: "Plan" }).fill("Nitrofurantoin 100 mg PO BID x 5 days. Hydration counseling.");
    await page.getByRole("combobox", { name: /co-signature/i }).click();
    await page.getByRole("option", { name: INSTRUCTOR_NAME }).click();
    await page.getByRole("button", { name: "Submit for signature" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Submit for signature" }).click();
    await expect(page.getByText(/Submitted to Joe Mota/)).toBeVisible();
    await signOut(page);
  });

  await test.step("instructor reviews the note", async () => {
    await signIn(page, INSTRUCTOR);
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /Review queue/ }).click();
    await expect(page.getByRole("heading", { name: "Review queue" }).first()).toBeVisible();
    await page.getByRole("button", { name: `Review note by ${STUDENT_NAME}` }).first().click();
    await expect(page.getByText("Nitrofurantoin 100 mg PO BID").first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Answer key" })).toBeVisible();
  });

  await test.step("instructor sees the student's activity in the audit trail", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Activity log" }).click();
    await expect(page.getByText(STUDENT_NAME).first()).toBeVisible();
    await expect(page.getByText(/note/i).first()).toBeVisible();
    await signOut(page);
  });
});
