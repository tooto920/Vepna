import { expect, type Page, test } from "@playwright/test";
import { actionUrl, waitForMail } from "./helpers/mailpit";

const demoPassword = process.env.VEPNA_E2E_DEMO_PASSWORD;
const apiBaseUrl = process.env.VEPNA_E2E_API_URL ?? "http://localhost:8000";
const organizationSlug = "vepna-demo";

async function login(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Heslo").fill(password);
  await page.getByLabel("Identifikátor školy").fill(organizationSlug);
  await page.getByRole("button", { name: "Přihlásit se" }).click();
  await expect(page.getByRole("heading", { name: "Výukový prostor" })).toBeVisible();
}

test.describe("real school-admin member lifecycle", () => {
  test.skip(!demoPassword, "Set VEPNA_E2E_DEMO_PASSWORD to the development seed password");

  test("admin and account screens reflow without page overflow", async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    await login(page, "admin@demo.vepna.local", demoPassword ?? "");
    await page.getByRole("link", { name: "Správa školy" }).click();
    await expect(page.getByRole("heading", { name: "Členové školy" })).toBeVisible();

    for (const viewport of [
      { width: 375, height: 812 },
      { width: 768, height: 900 },
      { width: 1280, height: 900 },
      { width: 1440, height: 900 },
      { width: 720, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(page.getByLabel("Jméno nebo e-mail")).toBeVisible();
      const hasDocumentOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      );
      expect(hasDocumentOverflow, `admin page overflow at ${viewport.width}px`).toBe(false);
    }

    const lifecycleTrigger = page
      .locator("tbody")
      .getByRole("button", { name: "Deaktivovat", exact: true })
      .first();
    await lifecycleTrigger.click();
    const dialog = page.getByRole("dialog", { name: "Deaktivovat člena?" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Zrušit" }).click();
    await expect(dialog).toBeHidden();

    await page.getByRole("link", { name: "Můj účet" }).click();
    await expect(page.getByRole("heading", { name: "Můj účet" })).toBeVisible();
    for (const viewport of [
      { width: 375, height: 812 },
      { width: 768, height: 900 },
      { width: 1280, height: 900 },
      { width: 1440, height: 900 },
      { width: 720, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(page.getByRole("heading", { name: "Aktivní sessions" })).toBeVisible();
      const hasDocumentOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      );
      expect(hasDocumentOverflow, `settings page overflow at ${viewport.width}px`).toBe(false);
    }
    expect(consoleErrors).toEqual([]);
  });

  test("provisions, activates, assigns, deactivates and safely reactivates a student", async ({
    browser,
    page,
  }) => {
    const suffix = Date.now().toString(36);
    const email = `e2e-member-${suffix}@demo.vepna.local`;
    const memberPassword = `E2E-member-${suffix}-Safe!`;
    const initialName = `Testovací Student ${suffix}`;
    const updatedName = `Aktivní Student ${suffix}`;

    await login(page, "admin@demo.vepna.local", demoPassword ?? "");
    await page.getByRole("link", { name: "Správa školy" }).click();
    await expect(page.getByRole("heading", { name: "Členové školy" })).toBeVisible();

    await page.getByLabel("Jméno a příjmení").fill(initialName);
    await page.getByLabel("E-mail", { exact: true }).fill(email);
    await page.getByLabel("Role", { exact: true }).first().selectOption("STUDENT");
    const invitationStartedAt = Date.now() - 1_000;
    await page.getByRole("button", { name: "Bezpečně založit účet" }).click();
    const invitation = await waitForMail({
      recipient: email,
      subject: "Pozvánka do Vepny — Vepna Demo Gymnázium",
      createdAfter: invitationStartedAt,
    });
    const activationUrl = actionUrl(invitation, "/activate");
    expect(activationUrl).toContain("/activate#org=vepna-demo&token=");
    await expect(page.getByText("Pozvánka odeslána").last()).toBeVisible();

    await page.goto(activationUrl);
    await page.getByLabel("Nové heslo", { exact: true }).fill(memberPassword);
    await page.getByLabel("Nové heslo znovu").fill(memberPassword);
    await page.getByRole("button", { name: "Aktivovat účet" }).click();
    await expect(page.getByRole("heading", { name: "Účet je aktivní" })).toBeVisible();

    await page.context().clearCookies();
    await login(page, email, memberPassword);
    await expect(page.getByRole("link", { name: "Správa školy" })).toHaveCount(0);
    const denied = await page.request.get(`${apiBaseUrl}/admin/members`);
    expect(denied.status()).toBe(403);

    await page.getByRole("link", { name: "Můj účet" }).click();
    await expect(page.getByRole("heading", { name: "Můj účet" })).toBeVisible();
    await page.getByLabel("Zobrazované jméno").fill(updatedName);
    await page.getByRole("button", { name: "Uložit profil" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Profil byl uložen." })).toBeVisible();
    await expect(page.getByText("Tato session")).toBeVisible();
    const memberState = await page.context().storageState();

    await page.context().clearCookies();
    await login(page, "admin@demo.vepna.local", demoPassword ?? "");
    await page.getByRole("link", { name: "Správa školy" }).click();
    await page.getByLabel("Jméno nebo e-mail").fill(email);
    const memberRow = page.locator("tbody tr").filter({ hasText: email });
    await expect(memberRow).toContainText(updatedName);
    await expect(memberRow).toContainText("Aktivní");

    await memberRow.getByLabel(`Třída pro ${updatedName}`).selectOption({ label: "1.A" });
    await memberRow.getByRole("button", { name: "Přiřadit" }).click();
    await expect(memberRow).toContainText("1.A");

    await memberRow.getByRole("button", { name: "Deaktivovat", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Deaktivovat člena?" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Deaktivovat", exact: true }).click();
    await expect(memberRow).toContainText("Deaktivovaný");
    await expect(memberRow).not.toContainText("1.A");

    const staleContext = await browser.newContext({ storageState: memberState });
    const staleResponse = await staleContext.request.get(`${apiBaseUrl}/auth/me`);
    expect(staleResponse.status()).toBe(401);
    await staleContext.close();

    await memberRow.getByRole("button", { name: "Reaktivovat", exact: true }).click();
    const reactivateDialog = page.getByRole("dialog", { name: "Reaktivovat člena?" });
    await reactivateDialog.getByRole("button", { name: "Reaktivovat", exact: true }).click();
    await expect(memberRow).toContainText("Aktivní");
    await expect(memberRow.getByRole("button", { name: "Odebrat" })).toHaveCount(0);

    await page.context().clearCookies();
    await login(page, email, memberPassword);
    const preResetState = await page.context().storageState();
    await page.goto("/forgot-password");
    await page.getByLabel("E-mail").fill(email);
    const resetStartedAt = Date.now() - 1_000;
    await page.getByRole("button", { name: "Poslat bezpečný odkaz" }).click();
    await expect(page.getByRole("heading", { name: "Zkontrolujte e-mail" })).toBeVisible();
    const resetMail = await waitForMail({
      recipient: email,
      subject: "Obnovení hesla ve Vepně",
      createdAfter: resetStartedAt,
    });
    const resetUrl = actionUrl(resetMail, "/reset-password");
    const resetPassword = `Reset-${suffix}-Secure!`;
    await page.goto(resetUrl);
    await page.getByLabel("Nové heslo", { exact: true }).fill(resetPassword);
    await page.getByLabel("Nové heslo znovu").fill(resetPassword);
    await page.getByRole("button", { name: "Změnit heslo" }).click();
    await expect(page.getByRole("heading", { name: "Heslo je změněné" })).toBeVisible();

    const preResetContext = await browser.newContext({ storageState: preResetState });
    expect((await preResetContext.request.get(`${apiBaseUrl}/auth/me`)).status()).toBe(401);
    await preResetContext.close();
    await page.context().clearCookies();
    await login(page, email, resetPassword);

    await page.goto(resetUrl);
    await page.getByLabel("Nové heslo", { exact: true }).fill(resetPassword);
    await page.getByLabel("Nové heslo znovu").fill(resetPassword);
    await page.getByRole("button", { name: "Změnit heslo" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "neplatný nebo vypršel" })).toBeVisible();

    await page.context().clearCookies();
    await login(page, "admin@demo.vepna.local", demoPassword ?? "");
    const audit = await page.request.get(`${apiBaseUrl}/admin/audit?limit=200`);
    expect(audit.status()).toBe(200);
    const actions = (await audit.json()) as Array<{ action: string; resource_id: string | null }>;
    expect(actions.some((event) => event.action === "member.provisioned")).toBe(true);
    expect(actions.some((event) => event.action === "member.deactivated")).toBe(true);
    expect(actions.some((event) => event.action === "member.reactivated")).toBe(true);
  });
});
