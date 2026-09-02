import { expect, type Page, test } from "@playwright/test";
import { totp } from "./helpers/totp";

const password = process.env.VEPNA_E2E_DEMO_PASSWORD;
const apiBaseUrl = process.env.VEPNA_E2E_API_URL ?? "http://localhost:8000";

async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Heslo").fill(password ?? "");
  await page.getByLabel("Identifikátor školy").fill("vepna-demo");
  await page.getByRole("button", { name: "Přihlásit se" }).click();
  await expect(page.getByRole("heading", { name: "Výukový prostor" })).toBeVisible();
}

test.describe("real platform control", () => {
  test.skip(!password, "Set VEPNA_E2E_DEMO_PASSWORD to the development seed password");

  test("school roles cannot enter the platform surface", async ({ page }) => {
    await login(page, "teacher@demo.vepna.local");
    await page.goto("/platform");
    await expect(
      page.getByRole("alert").filter({ hasText: "Platform Control není dostupný" }),
    ).toBeVisible();
    const direct = await page.request.get(`${apiBaseUrl}/platform/users`);
    expect(direct.status()).toBe(403);
  });

  test("operator stages, applies, re-authenticates and audits account control", async ({
    browser,
    page,
  }) => {
    const runtimeErrors: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error") runtimeErrors.push(message.text());
    });
    page.on("pageerror", (error) => runtimeErrors.push(error.message));

    const studentContext = await browser.newContext();
    const studentPage = await studentContext.newPage();
    await login(studentPage, "student3@demo.vepna.local");

    await login(page, "admin@demo.vepna.local");
    await page.goto("/platform");
    await expect(page.getByRole("heading", { name: "Řízení platformy Vepna" })).toBeVisible();

    for (const viewport of [
      { width: 375, height: 812 },
      { width: 640, height: 900 }, // 1280 CSS pixels at 200% browser zoom.
      { width: 768, height: 900 },
      { width: 1280, height: 900 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      );
      expect(overflow, `platform page overflow at ${viewport.width}px`).toBe(false);
    }

    for (const tabName of ["Uživatelé", "Organizace", "Bezpečnost", "Audit", "Přehled"]) {
      const tab = page.getByRole("tab", { name: tabName });
      await tab.click();
      await expect(tab).toHaveAttribute("aria-selected", "true");
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      );
      expect(overflow, `platform ${tabName} view has document overflow`).toBe(false);
    }

    await page.getByRole("tab", { name: "Uživatelé" }).click();
    await page.getByLabel("Hledat jméno nebo e-mail").fill("student3@demo.vepna.local");
    const row = page.locator("tbody tr").filter({ hasText: "student3@demo.vepna.local" });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Řídit účet" }).click();
    await page.getByLabel("Důvod administrativní akce").fill("E2E temporary review");
    await page.getByRole("button", { name: "Pozastavit" }).click();
    await expect(page.getByRole("heading", { name: "1 čekajících změn" })).toBeVisible();
    await page.getByRole("button", { name: "Použít změny" }).click();
    await expect(page.getByRole("status")).toContainText("Použito změn: 1");
    expect((await studentContext.request.get(`${apiBaseUrl}/auth/me`)).status()).toBe(401);

    await row.getByRole("button", { name: "Řídit účet" }).click();
    await page.getByLabel("Důvod administrativní akce").fill("E2E review completed");
    await page.getByRole("button", { name: "Reaktivovat" }).click();
    await page.getByLabel("Současné heslo pro zvýšené oprávnění").fill(password ?? "");
    await page.getByRole("button", { name: "Použít změny" }).click();
    await expect(page.getByRole("status")).toContainText("Použito změn: 1");

    await page.getByRole("tab", { name: "Audit" }).click();
    await expect(page.getByText("platform.action.suspend_user").first()).toBeVisible();
    await expect(page.getByText("platform.action.reactivate_user").first()).toBeVisible();
    await studentContext.close();
    expect(runtimeErrors).toEqual([]);
  });

  test("operator enrolls TOTP, rejects replay, uses recovery and disables MFA", async ({ page }) => {
    await login(page, "admin@demo.vepna.local");
    await page.goto("/platform");
    await page.getByRole("tab", { name: "MFA" }).click();

    await page.getByLabel("Současné heslo").fill(password ?? "");
    await page.getByRole("button", { name: "Ověřit", exact: true }).click();
    await page.getByRole("button", { name: "Zahájit bezpečné nastavení" }).click();
    const secret = (await page.getByTestId("mfa-secret").textContent())?.trim();
    expect(secret).toBeTruthy();
    const enrollmentCode = totp(secret ?? "");
    await page.getByLabel("První šestimístný kód").fill(enrollmentCode);
    await page.getByRole("button", { name: "Ověřit a zapnout MFA" }).click();
    const recoveryCodeItems = page.locator('[aria-label="Jednorázové recovery kódy"] code');
    await expect(recoveryCodeItems).toHaveCount(10);
    const recoveryCodes = await recoveryCodeItems.allTextContents();
    await page.getByRole("button", { name: "Potvrzuji bezpečné uložení" }).click();

    await page.getByLabel("Současné heslo").fill(password ?? "");
    await page.getByLabel("TOTP nebo recovery kód").fill(enrollmentCode);
    await page.getByRole("button", { name: "Ověřit", exact: true }).click();
    await expect(page.getByRole("alert")).toBeVisible();

    await page.getByLabel("TOTP nebo recovery kód").fill(recoveryCodes[0]);
    await page.getByRole("button", { name: "Ověřit", exact: true }).click();
    await expect(page.getByText("Totožnost byla znovu ověřena.")).toBeVisible();

    const users = await page.request.get(
      `${apiBaseUrl}/platform/users?q=${encodeURIComponent("teacher@demo.vepna.local")}&limit=10`,
    );
    expect(users.status()).toBe(200);
    const teacher = ((await users.json()) as { items: Array<{ id: string; email: string }> }).items.find(
      (item) => item.email === "teacher@demo.vepna.local",
    );
    expect(teacher).toBeTruthy();
    const csrf = (await page.context().cookies()).find((cookie) => cookie.name === "vepna_csrf");
    expect(csrf?.value).toBeTruthy();
    const action = await page.request.post(`${apiBaseUrl}/platform/actions/apply`, {
      headers: { Origin: "http://localhost:3000", "X-CSRF-Token": csrf?.value ?? "" },
      data: { actions: [{ action: "REVOKE_SESSIONS", target_user_id: teacher?.id }] },
    });
    expect(action.status()).toBe(200);

    await page.getByLabel("TOTP nebo recovery kód pro vypnutí").fill(recoveryCodes[1]);
    await page.getByRole("button", { name: "Vypnout MFA" }).click();
    await expect(page.getByText("Platformové MFA bylo vypnuto")).toBeVisible();
    await expect(page.getByText("Vypnuté", { exact: true })).toBeVisible();
  });
});
