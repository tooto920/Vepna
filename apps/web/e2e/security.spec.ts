import { expect, type Page, test } from "@playwright/test";

const password = process.env.VEPNA_E2E_DEMO_PASSWORD;
const apiBaseUrl = process.env.VEPNA_E2E_API_URL ?? "http://localhost:8000";

async function loginStudent(page: Page) {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill("student@demo.vepna.local");
  await page.getByLabel("Heslo").fill(password ?? "");
  await page.getByLabel("Identifikátor školy").fill("vepna-demo");
  await page.getByRole("button", { name: "Přihlásit se" }).click();
  await expect(page.getByRole("heading", { name: "Výukový prostor" })).toBeVisible();
}

test.describe("browser authentication boundaries", () => {
  test.skip(!password, "Set VEPNA_E2E_DEMO_PASSWORD to the password used by seed_dev.py");

  test("wrong password is generic and creates no authenticated session", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("E-mail").fill("admin@demo.vepna.local");
    await page.getByLabel("Heslo").fill("definitely-wrong-password");
    await page.getByLabel("Identifikátor školy").fill("vepna-demo");
    await page.getByRole("button", { name: "Přihlásit se" }).click();
    await expect(
      page.getByRole("alert").filter({ hasText: "Neplatné přihlašovací údaje" }),
    ).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
  });

  test("student cookie, CSRF, role and guessed-object boundaries fail closed", async ({ page }) => {
    await loginStudent(page);

    const browserCookies = await page.evaluate(() => document.cookie);
    expect(browserCookies).toContain("vepna_csrf=");
    expect(browserCookies).not.toContain("vepna_session=");
    expect(browserCookies).not.toContain("vepna_org=");

    const csrf = browserCookies
      .split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith("vepna_csrf="))
      ?.split("=", 2)[1];
    expect(csrf).toBeTruthy();

    const missingCsrf = await page.request.post(`${apiBaseUrl}/auth/logout`, {
      headers: { Origin: "http://localhost:3000" },
    });
    expect(missingCsrf.status()).toBe(403);
    const invalidCsrf = await page.request.post(`${apiBaseUrl}/auth/logout`, {
      headers: {
        Origin: "http://localhost:3000",
        "X-CSRF-Token": "forged-csrf-token-that-does-not-match-session",
      },
    });
    expect(invalidCsrf.status()).toBe(403);

    const forbiddenMembers = await page.request.get(`${apiBaseUrl}/orgs/current/members`);
    expect(forbiddenMembers.status()).toBe(403);
    const forbiddenClass = await page.request.post(`${apiBaseUrl}/classes`, {
      headers: { Origin: "http://localhost:3000", "X-CSRF-Token": csrf ?? "" },
      data: { name: "Pokus o eskalaci", academic_year: "2026/2027" },
    });
    expect(forbiddenClass.status()).toBe(403);
    const forgedRole = await page.request.post(`${apiBaseUrl}/classes`, {
      headers: { Origin: "http://localhost:3000", "X-CSRF-Token": csrf ?? "" },
      data: {
        name: "Pokus o eskalaci",
        academic_year: "2026/2027",
        role: "SCHOOL_ADMIN",
        organization_id: "00000000-0000-0000-0000-000000000000",
      },
    });
    expect(forgedRole.status()).toBe(422);
    const guessedObject = await page.request.get(
      `${apiBaseUrl}/assignments/00000000-0000-4000-8000-000000000001`,
    );
    expect(guessedObject.status()).toBe(404);
    const forbiddenInsights = await page.request.get(
      `${apiBaseUrl}/classes/00000000-0000-4000-8000-000000000001/insights`,
    );
    expect(forbiddenInsights.status()).toBe(403);
    const ownProgress = await page.request.get(
      `${apiBaseUrl}/progress/me?student_user_id=00000000-0000-4000-8000-000000000001`,
    );
    expect(ownProgress.status()).toBe(200);

    await page.getByRole("button", { name: "Odhlásit se" }).click();
    await expect(page).toHaveURL(/\/login\?reason=logged-out/);
    const revoked = await page.request.get(`${apiBaseUrl}/auth/me`);
    expect(revoked.status()).toBe(401);
  });

  test("AI Tutor degrades safely and never exposes a browser-to-Ollama path", async ({ page }) => {
    const browserDestinations: string[] = [];
    page.on("request", (request) => browserDestinations.push(request.url()));
    await loginStudent(page);
    await page.getByRole("link", { name: "AI Tutor", exact: true }).click();

    await expect(page).toHaveURL(/\/tutor/);
    await expect(page.getByRole("heading", { name: "AI Tutor" })).toBeVisible();
    await expect(page.getByText("AI Tutor není v tomto prostředí zapnutý.")).toBeVisible();
    await expect(page.getByRole("button", { name: /Odeslat/ })).toBeDisabled();

    const csrf = (await page.evaluate(() => document.cookie))
      .split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith("vepna_csrf="))
      ?.split("=", 2)[1];
    const forgedConversation = await page.request.post(`${apiBaseUrl}/ai/conversations`, {
      headers: { Origin: "http://localhost:3000", "X-CSRF-Token": csrf ?? "" },
      data: {
        title: "Pokus o cizí konverzaci",
        owner_user_id: "00000000-0000-4000-8000-000000000001",
        organization_id: "00000000-0000-4000-8000-000000000002",
      },
    });
    expect(forgedConversation.status()).toBe(422);
    expect(
      browserDestinations.some((url) => url.includes(":11434") || url.includes("/api/chat")),
    ).toBe(false);
  });
});
