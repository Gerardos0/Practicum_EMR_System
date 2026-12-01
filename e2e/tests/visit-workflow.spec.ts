import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { freshAssignedCase, openChart, signIn, signOut } from "./helpers";

/**
 * The guided office visit, start to finish: check in, rooming (vitals, allergy and medication review),
 * orders, a result, the note routed for co-signature, the instructor co-signs, and the student checks out.
 * Every step is driven from the visit workspace's rail and its Continue button.
 */
const STUDENT = "maria.gonzalez@miners.utep.edu";
const INSTRUCTOR = "joe.mota@utep.edu";

const rail = (page: Page) => page.getByRole("navigation", { name: "Visit steps" });
const railStep = (page: Page, name: string) => rail(page).getByRole("button", { name: new RegExp(`^${name}`) });
const footerButton = (page: Page, name: string | RegExp) => page.getByRole("button", { name, exact: typeof name === "string" });

async function expectDone(page: Page, step: string) {
  await expect(railStep(page, step)).toContainText("Done");
}

test("student runs an office visit from check-in to checkout", async ({ page }) => {
  const chart = await freshAssignedCase(INSTRUCTOR, STUDENT);

  await test.step("the chart leads into the visit", async () => {
    await signIn(page, STUDENT);
    await openChart(page, chart.mrn);
    const strip = page.getByRole("region", { name: "Visit progress" });
    await expect(strip).toBeVisible();
    await strip.getByRole("link", { name: "Start visit" }).click();
    await expect(page).toHaveURL(/\/visit/);
    await expect(rail(page)).toBeVisible();
  });

  await test.step("check in", async () => {
    await footerButton(page, "Check in").click();
    await expectDone(page, "Check in");
    await expect(railStep(page, "Medication history")).toHaveAttribute("aria-current", "step");
  });

  await test.step("medication history: vitals, allergies, what the patient actually takes", async () => {
    await expect(footerButton(page, "Finish medication history")).toBeDisabled();
    await page.getByRole("combobox", { name: "Label" }).fill("BP");
    await page.getByLabel("Value", { exact: true }).fill("118/76");
    await page.getByRole("button", { name: "Add vital" }).click();
    await expect(page.getByRole("cell", { name: "118/76" })).toBeVisible();
    await page.getByRole("button", { name: "Mark allergies reviewed" }).click();
    await expect(page.getByText(/Reviewed by Maria Gonzalez/).first()).toBeVisible();
    // Reconcile every active medication, then complete the history.
    const complete = page.getByRole("button", { name: "Complete medication history" });
    await expect(complete).toBeDisabled();
    const meds = page.getByRole("group", { name: /^Medication history: / });
    const count = await meds.count();
    expect(count).toBeGreaterThan(0);
    for (let i = 0; i < count; i += 1) {
      await meds.nth(i).getByRole("button", { name: "Save" }).click();
      await expect(meds.nth(i).getByText("Taking as prescribed")).toBeVisible();
    }
    await complete.click();
    await expect(page.getByText(/Completed by Maria Gonzalez/)).toBeVisible();
    await footerButton(page, "Finish medication history").click();
    await expectDone(page, "Medication history");
  });

  await test.step("start the visit and order a lab", async () => {
    await footerButton(page, "Start visit").click();
    await page.getByLabel("Lab test").fill("Urinalysis with microscopy");
    await page.getByLabel("Specimen").fill("Urine, clean catch");
    await page.getByRole("button", { name: "Place order" }).click();
    await expect(railStep(page, "Orders")).toContainText("1 order placed");
    await expect(railStep(page, "Monitoring")).toContainText("1 pending");
  });

  await test.step("enter the result", async () => {
    await footerButton(page, "Continue: Monitoring").click();
    await page.getByRole("button", { name: "Enter result" }).click();
    const form = page.getByRole("group", { name: "Result for Urinalysis with microscopy" });
    await form.getByLabel("Test or analyte").fill("Urine WBC");
    await form.getByRole("textbox", { name: /^Result/ }).fill("35");
    await form.getByLabel("Unit").fill("/HPF");
    await form.getByLabel("Reference range").fill("0-5");
    await form.getByRole("button", { name: "Save result" }).click();
    await expect(railStep(page, "Monitoring")).toContainText("All resulted");
  });

  await test.step("write the note and route it to the instructor", async () => {
    await footerButton(page, "Continue: Note").click();
    await footerButton(page, "Start note").click();
    await expect(page.getByRole("link", { name: "Return to visit" })).toBeVisible();
    await page.getByRole("textbox", { name: "Subjective" }).fill("Burning with urination for two days.");
    await page.getByRole("textbox", { name: "Assessment" }).fill("Uncomplicated cystitis; pyuria on urinalysis.");
    await page.getByRole("textbox", { name: "Plan" }).fill("Nitrofurantoin 100 mg twice daily for 5 days. Avoid sulfa (allergy).");
    await page.getByRole("combobox", { name: /co-signature/i }).click();
    await page.getByRole("option", { name: "Joe Mota" }).click();
    await page.getByRole("button", { name: "Submit for signature" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Submit for signature" }).click();
    // Signing returns the student to the visit, on the sign step.
    await expect(page).toHaveURL(/\/visit\?step=sign/);
    await expect(page.getByText(/Waiting for co-signature/)).toBeVisible();
    await expect(railStep(page, "Sign & route")).toContainText("Done");
  });

  await test.step("checkout waits for the co-signature", async () => {
    await railStep(page, "Checkout").click();
    await expect(page.getByText(/Checkout waits until your instructor co-signs/).first()).toBeVisible();
    await expect(footerButton(page, "Check out")).toBeDisabled();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const blocking = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(blocking.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
    await signOut(page);
  });

  await test.step("instructor co-signs", async () => {
    await signIn(page, INSTRUCTOR);
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /review/i }).first().click();
    await page.getByRole("listitem").filter({ hasText: `${chart.lastName}, ` })
      .getByRole("button", { name: /Review note by Maria Gonzalez/ }).first().click();
    await expect(page.getByText(chart.mrn).first()).toBeVisible();
    await page.getByRole("button", { name: "Co-sign and accept" }).click();
    await expect(page.getByText(/co-signed/i).first()).toBeVisible();
    await signOut(page);
  });

  await test.step("student checks the patient out", async () => {
    await signIn(page, STUDENT);
    await openChart(page, chart.mrn);
    await page.getByRole("region", { name: "Visit progress" }).getByRole("link", { name: "Continue visit" }).click();
    await railStep(page, "Checkout").click();
    await footerButton(page, "Check out").click();
    await expectDone(page, "Checkout");
    await expect(page.getByText(/Visit checked out/).first()).toBeVisible();
  });
});
