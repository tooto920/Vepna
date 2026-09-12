import { expect, test } from "@playwright/test";

const password = process.env.VEPNA_E2E_DEMO_PASSWORD;
const realAiEnabled = process.env.VEPNA_E2E_REAL_AI === "true";

test("real Ollama response streams through Vepna and persists", async ({ page }) => {
  test.skip(!password || !realAiEnabled, "Requires the seeded stack and an explicitly enabled real AI provider");
  test.setTimeout(120_000);

  await page.goto("/login");
  await page.getByLabel("E-mail").fill("student@demo.vepna.local");
  await page.getByLabel("Heslo").fill(password ?? "");
  await page.getByLabel("Identifikátor školy").fill("vepna-demo");
  await page.getByRole("button", { name: "Přihlásit se" }).click();
  await expect(page.getByRole("heading", { name: "Výukový prostor" })).toBeVisible();
  await page.getByRole("link", { name: "AI Tutor", exact: true }).click();

  await expect(page.getByText("Připraven", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Nová konverzace" }).click();
  await page
    .getByLabel("Zpráva pro AI Tutora")
    .fill("Vysvětli mi jednou krátkou nápovědou, k čemu je v Pythonu cyklus for.");
  await page.getByRole("button", { name: /Odeslat/ }).click();

  const assistantTurn = page.getByTestId("tutor-message-assistant").last();
  await expect(assistantTurn).toBeVisible();
  await expect(assistantTurn).not.toContainText("generuje…", { timeout: 90_000 });
  const answer = (await assistantTurn.getByTestId("tutor-message-content").textContent()) ?? "";
  expect(answer.length).toBeGreaterThan(40);

  await page.reload();
  await expect(
    page.getByTestId("tutor-message-assistant").last().getByTestId("tutor-message-content"),
  ).toHaveText(answer, { timeout: 15_000 });
});
