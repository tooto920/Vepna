import { expect, test } from "@playwright/test";

const password = process.env.VEPNA_E2E_DEMO_PASSWORD;

test("progress workspace stays usable across supported widths and 200% equivalent", async ({ page }) => {
  test.skip(!password, "Set VEPNA_E2E_DEMO_PASSWORD to the password used by seed_dev.py");

  await page.goto("/login");
  await page.getByLabel("E-mail").fill("student@demo.vepna.local");
  await page.getByLabel("Heslo").fill(password ?? "");
  await page.getByLabel("Identifikátor školy").fill("vepna-demo");
  await page.getByRole("button", { name: "Přihlásit se" }).click();
  await expect(page.getByRole("heading", { name: "Můj studijní pokrok" })).toBeVisible();

  for (const viewport of [
    { width: 375, height: 812 },
    { width: 768, height: 900 },
    { width: 1280, height: 900 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(page.getByRole("heading", { name: "Můj studijní pokrok" })).toBeVisible();
    await expect(page.getByLabel("Hledat úlohu")).toBeVisible();
    const hasDocumentOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
    );
    expect(hasDocumentOverflow, `document overflow at ${viewport.width}px`).toBe(false);
  }

  // A 720 CSS-pixel viewport represents a 1440px display at 200% browser zoom.
  await page.setViewportSize({ width: 720, height: 900 });
  await expect(page.getByRole("heading", { name: "Můj studijní pokrok" })).toBeVisible();
  await page.getByLabel("Stav", { exact: true }).selectOption("GRADED");
  const hasZoomOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
  expect(hasZoomOverflow, "document overflow at the 200% zoom equivalent").toBe(false);
});
