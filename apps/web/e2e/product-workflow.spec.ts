import { expect, type Page, test } from "@playwright/test";

const password = process.env.VEPNA_E2E_DEMO_PASSWORD;
const organizationSlug = "vepna-demo";

async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Heslo").fill(password ?? "");
  await page.getByLabel("Identifikátor školy").fill(organizationSlug);
  await page.getByRole("button", { name: "Přihlásit se" }).click();
  await expect(page.getByRole("heading", { name: "Výukový prostor" })).toBeVisible();
}

async function logout(page: Page) {
  await page.getByRole("button", { name: "Odhlásit se" }).click();
  await expect(page).toHaveURL(/\/login\?reason=logged-out/);
}

async function expectNotification(page: Page, title: string, markRead = false) {
  await page.getByRole("button", { name: /^Oznámení/ }).click();
  const panel = page.getByRole("region", { name: "Oznámení" });
  await expect(panel).toBeVisible();
  await expect(panel.getByText(title, { exact: true })).toBeVisible();
  if (markRead) {
    const markButton = panel.getByRole("button", {
      name: `Označit „${title}“ jako přečtené`,
    });
    await markButton.click();
    await expect(markButton).toBeHidden();
  }
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
}

test.describe("real school workflow", () => {
  test.skip(!password, "Set VEPNA_E2E_DEMO_PASSWORD to the password used by seed_dev.py");
  test.describe.configure({ mode: "serial" });

  test("admin confirms the seeded organization, class and roster", async ({ page }) => {
    await login(page, "admin@demo.vepna.local");
    await expect(page.getByText("Vepna Demo Gymnázium").first()).toBeVisible();
    await expect(page.getByRole("button", { name: /1\.A/ })).toBeVisible();
    await expect(page.locator("li").filter({ hasText: "Eliška Novotná" }).first()).toBeVisible();
    await expect(page.getByTestId("admin-tools")).toBeVisible();
    await logout(page);
  });

  test("teacher publishes, student submits, teacher reviews and student sees result", async ({ page }) => {
    const suffix = Date.now().toString(36);
    const courseTitle = `E2E algoritmy ${suffix}`;
    const lessonTitle = `Cyklus ${suffix}`;
    const assignmentTitle = `Počítadlo ${suffix}`;

    await login(page, "teacher@demo.vepna.local");
    await page.getByLabel("Název kurzu").fill(courseTitle);
    await page.getByLabel("Popis").fill("Kurz vytvořený skutečným prohlížečovým testem.");
    await page.getByRole("button", { name: "Vytvořit kurz" }).click();
    await expect(page.getByText(`Kurz ${courseTitle} byl vytvořen.`)).toBeVisible();

    await page.getByLabel("Název lekce").fill(lessonTitle);
    await page.getByLabel("Shrnutí").fill("Procvičení cyklu for nad číselnou řadou.");
    await page.getByRole("button", { name: "Vytvořit lekci" }).click();
    await expect(page.getByText(`Lekce ${lessonTitle} byla vytvořena.`)).toBeVisible();

    await page
      .getByTestId("create-assignment-form")
      .getByLabel("Lekce", { exact: true })
      .selectOption({ label: `1. ${lessonTitle}` });
    await page.getByLabel("Název úlohy").fill(assignmentTitle);
    await page.getByLabel("Zadání").fill("Vypiš čísla od 1 do 5 pomocí cyklu for.");
    await page.getByRole("button", { name: "Uložit koncept" }).click();
    await expect(page.getByText(new RegExp(`Koncept úlohy ${assignmentTitle}`))).toBeVisible();

    const teacherAssignment = page.locator("article").filter({ hasText: assignmentTitle });
    await teacherAssignment.getByRole("button", { name: "Publikovat úlohu" }).click();
    await expect(teacherAssignment.getByText("Publikováno")).toBeVisible();
    await logout(page);

    await login(page, "student@demo.vepna.local");
    await expectNotification(page, `Nové zadání: ${assignmentTitle}`, true);
    const studentAssignment = page.locator("article").filter({ hasText: assignmentTitle });
    await expect(studentAssignment).toBeVisible();
    await studentAssignment.getByLabel("Vaše řešení").fill("for cislo in range(1, 6):\n    print(cislo)");
    await studentAssignment.getByRole("button", { name: "Odevzdat řešení" }).click();
    await expect(studentAssignment.getByText("Odevzdání č. 1 přijato")).toBeVisible();
    const studentProgress = page.getByTestId("student-progress");
    await expect(studentProgress.getByRole("heading", { name: "Můj studijní pokrok" })).toBeVisible();
    await logout(page);

    await login(page, "teacher@demo.vepna.local");
    await expectNotification(page, `Nové odevzdání: ${assignmentTitle}`);
    const classInsights = page.getByTestId("class-insights");
    await expect(classInsights.getByRole("heading", { name: /Přehled třídy 1\.A/ })).toBeVisible();
    await classInsights.getByLabel("Student nebo úloha").fill(assignmentTitle);
    await expect(classInsights.getByText(assignmentTitle).first()).toBeVisible();
    const reviewAssignment = page.locator("article").filter({ hasText: assignmentTitle });
    await reviewAssignment.getByRole("button", { name: "Načíst odevzdání" }).click();
    await expect(reviewAssignment.getByText("Eliška Novotná")).toBeVisible();
    await reviewAssignment.getByLabel("Hodnocení v procentech").fill("93");
    await reviewAssignment.getByLabel("Zpětná vazba").fill("Správně použitý range i odsazení.");
    await reviewAssignment.getByRole("button", { name: "Uložit hodnocení" }).click();
    await expect(reviewAssignment.getByText("Hodnocení bylo uloženo.")).toBeVisible();
    await logout(page);

    await login(page, "student@demo.vepna.local");
    await expectNotification(page, `Hodnocení je připravené: ${assignmentTitle}`);
    const resultAssignment = page.locator("article").filter({ hasText: assignmentTitle });
    await expect(resultAssignment.getByText("Stav: Ohodnoceno")).toBeVisible();
    await expect(resultAssignment.getByText("Výsledek: 93 %")).toBeVisible();
    await expect(resultAssignment.getByText("Zpětná vazba: Správně použitý range i odsazení.")).toBeVisible();
    await expect(page.getByTestId("student-progress").getByText(assignmentTitle).first()).toBeVisible();
  });
});
