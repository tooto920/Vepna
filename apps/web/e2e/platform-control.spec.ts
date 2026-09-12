import { expect, type CDPSession, type Page, test } from "@playwright/test";
import { totp } from "./helpers/totp";

const password = process.env.VEPNA_E2E_DEMO_PASSWORD;
const apiBaseUrl = process.env.VEPNA_E2E_API_URL ?? "http://localhost:8000";

async function login(page: Page, email: string, organization = "vepna-demo") {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Heslo").fill(password ?? "");
  await page.getByLabel("Identifikátor školy").fill(organization);
  await page.getByRole("button", { name: "Přihlásit se" }).click();
}

const virtualAuthenticatorOptions = {
  protocol: "ctap2" as const,
  transport: "internal" as const,
  hasResidentKey: true,
  hasUserVerification: true,
  isUserVerified: true,
  automaticPresenceSimulation: true,
};

async function addVirtualPasskey(cdp: CDPSession) {
  return cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: virtualAuthenticatorOptions,
  });
}

async function enableVirtualPasskey(page: Page) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  const { authenticatorId } = await addVirtualPasskey(cdp);
  return { cdp, authenticatorId };
}

test.describe("real Operations HQ authorization", () => {
  test.skip(!password, "Set VEPNA_E2E_DEMO_PASSWORD to the development seed password");
  test.describe.configure({ mode: "serial" });

  test("school roles cannot enter or query the platform surface", async ({ page }) => {
    await login(page, "teacher@demo.vepna.local");
    await expect(page.getByRole("heading", { name: "Výukový prostor" })).toBeVisible();
    await page.goto("/platform");
    await expect(
      page.getByRole("alert").filter({ hasText: "Platform Control není dostupný" }),
    ).toBeVisible();
    expect((await page.request.get(`${apiBaseUrl}/platform/overview`)).status()).toBe(403);
    expect((await page.request.get(`${apiBaseUrl}/platform/credentials`)).status()).toBe(403);
  });

  test("operator completes both doors, loads real operations data, then revokes trust", async ({
    page,
  }) => {
    const runtimeErrors: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error") runtimeErrors.push(message.text());
    });
    page.on("pageerror", (error) => runtimeErrors.push(error.message));
    const virtualPasskey = await enableVirtualPasskey(page);

    // A blank school selector deliberately requests a membership-free platform session.
    await login(page, "admin@demo.vepna.local", "");
    await expect(page.getByRole("heading", { name: "Platformový vault je uzamčený" })).toBeVisible();
    expect((await page.request.get(`${apiBaseUrl}/platform/overview`)).status()).toBe(403);

    await page.getByLabel("Současné heslo").fill(password ?? "");
    await page.getByRole("button", { name: "Ověřit heslo" }).click();
    await expect(page.getByRole("heading", { name: "Platformové MFA" })).toBeVisible();
    await page.getByRole("button", { name: "Zahájit bezpečné nastavení" }).click();
    const secret = (await page.getByTestId("mfa-secret").textContent())?.trim();
    expect(secret).toBeTruthy();
    await page.getByLabel("První šestimístný kód").fill(totp(secret ?? ""));
    await page.getByRole("button", { name: "Ověřit a zapnout MFA" }).click();
    const recoveryCodes = page.locator('[aria-label="Jednorázové recovery kódy"] code');
    await expect(recoveryCodes).toHaveCount(10);
    const recoveryCode = (await recoveryCodes.first().textContent())?.trim();
    expect(recoveryCode).toBeTruthy();
    await page.getByRole("button", { name: "Potvrzuji bezpečné uložení" }).click();

    await page.getByLabel("Název zařízení").fill("Playwright virtual authenticator");
    await page.getByRole("button", { name: "Zaregistrovat první passkey" }).click();
    await expect(page.getByRole("heading", { name: "Provozní centrum Vepny" })).toBeVisible();
    const overview = await page.request.get(`${apiBaseUrl}/platform/overview`);
    expect(overview.status()).toBe(200);
    expect((await overview.json()).total_organizations).toBeGreaterThan(0);

    await page.getByRole("tab", { name: "Organizace" }).click();
    await expect(page.getByText("Vepna Demo Gymnázium").first()).toBeVisible();

    // Prove that a previously registered passkey can unlock a fresh platform session.
    // The one-time recovery code avoids waiting for a new TOTP time step and exercises
    // the same server-side MFA boundary without weakening replay protection.
    await page.context().clearCookies();
    await login(page, "admin@demo.vepna.local", "");
    await expect(page.getByRole("heading", { name: "Platformový vault je uzamčený" })).toBeVisible();
    await page.getByLabel("Současné heslo").fill(password ?? "");
    await page.getByLabel("TOTP nebo recovery kód").fill(recoveryCode ?? "");
    await page.getByRole("button", { name: "Ověřit heslo a MFA" }).click();
    await expect(page.getByRole("heading", { name: "2. Ověřte autorizované zařízení" })).toBeVisible();
    let authenticationPayload: unknown;
    page.on("request", (request) => {
      if (request.url().endsWith("/platform/credentials/authentication/verify")) {
        authenticationPayload = request.postDataJSON();
      }
    });
    await page.getByRole("button", { name: "Odemknout pomocí passkey" }).click();
    await expect(page.getByRole("heading", { name: "Provozní centrum Vepny" })).toBeVisible();
    expect((await page.request.get(`${apiBaseUrl}/platform/overview`)).status()).toBe(200);
    expect(authenticationPayload).toBeTruthy();
    const csrf = (await page.context().cookies()).find((cookie) => cookie.name === "vepna_csrf");
    const replay = await page.request.post(
      `${apiBaseUrl}/platform/credentials/authentication/verify`,
      {
        headers: {
          Origin: "http://localhost:3000",
          "X-CSRF-Token": csrf?.value ?? "",
        },
        data: authenticationPayload,
      },
    );
    expect(replay.status()).toBe(401);

    for (const tabName of [
      "Přehled",
      "Uživatelé",
      "Organizace",
      "AI",
      "Infrastruktura",
      "Bezpečnost",
      "E-mail",
      "Sessions",
      "Audit",
      "Autorizovaná zařízení",
    ]) {
      const tab = page.getByRole("tab", { name: tabName, exact: true });
      await tab.click();
      await expect(tab).toHaveAttribute("aria-selected", "true");
    }

    for (const viewport of [
      { width: 375, height: 812 },
      { width: 640, height: 900 }, // Equivalent to 1280 CSS pixels at 200% zoom.
      { width: 768, height: 900 },
      { width: 1280, height: 900 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        ),
        `Operations HQ overflow at ${viewport.width}px`,
      ).toBe(false);
    }

    await page.getByRole("tab", { name: "Autorizovaná zařízení" }).click();
    let currentDevice = page.locator("li").filter({ hasText: "Aktuální passkey" });
    await expect(currentDevice.getByRole("textbox", { name: /Název passkey/ })).toHaveValue(
      "Playwright virtual authenticator",
    );
    await currentDevice
      .getByRole("textbox", { name: /Název passkey/ })
      .fill("Playwright verified passkey");
    await currentDevice.getByRole("button", { name: "Přejmenovat" }).click();
    currentDevice = page.locator("li").filter({ hasText: "Aktuální passkey" });
    await expect(currentDevice.getByRole("textbox", { name: /Název passkey/ })).toHaveValue(
      "Playwright verified passkey",
    );

    await virtualPasskey.cdp.send("WebAuthn.removeVirtualAuthenticator", {
      authenticatorId: virtualPasskey.authenticatorId,
    });
    await addVirtualPasskey(virtualPasskey.cdp);
    await page.getByLabel("Název nového passkey").fill("Backup virtual passkey");
    await page.getByRole("button", { name: "Přidat passkey" }).click();
    const backupInput = page.getByRole("textbox", { name: /Název passkey/ }).first();
    await expect(backupInput).toHaveValue("Backup virtual passkey");
    const backupDevice = backupInput.locator("xpath=ancestor::li");
    await expect(backupDevice).toContainText("Aktuální passkey");
    const originalDevice = page
      .getByRole("textbox", { name: /Název passkey/ })
      .nth(1)
      .locator("xpath=ancestor::li");
    await expect(originalDevice.getByRole("textbox", { name: /Název passkey/ })).toHaveValue(
      "Playwright verified passkey",
    );
    await page.getByRole("button", { name: "Odvolat všechny ostatní passkeys" }).click();
    await expect(originalDevice).toContainText("odvolán");

    currentDevice = page.locator("li").filter({ hasText: "Aktuální passkey" });
    await currentDevice.getByRole("button", { name: "Odvolat", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Platformový vault je uzamčený" })).toBeVisible();
    await expect(page.getByText("Bootstrap není autorizován")).toBeVisible();
    expect((await page.request.get(`${apiBaseUrl}/platform/overview`)).status()).toBe(403);
    expect(runtimeErrors).toEqual([]);
  });
});
