import { expect, test } from "@playwright/test";

test("new user can register, create org, create project, and manage tasks", async ({
  page,
}) => {
  const baseUrl = process.env.E2E_BASE_URL ?? "http://localhost:5173";
  const suffix = Date.now();

  await page.goto(`${baseUrl}/register`);
  await page.getByLabel("Full name").fill("E2E Manager");
  await page.getByLabel("Work email").fill(`e2e-${suffix}@example.com`);
  await page.getByLabel("Password (min 8 chars)").fill("Password123!");
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/onboarding/);
  await page.getByLabel("Organisation name").fill(`E2E Org ${suffix}`);
  await page.getByRole("button", { name: "Create organisation" }).click();

  await expect(page).toHaveURL(/\/projects/);
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByLabel("Project name").fill("E2E Project");
  await page.getByRole("button", { name: "Create project" }).click();

  await page.getByText("E2E Project").click();
  await page.getByPlaceholder("New task title…").fill("E2E First Task");
  await page.getByRole("button", { name: "Add task" }).click();
  await expect(page.getByText("E2E First Task").first()).toBeVisible();
  await page.reload();
  await expect(page.getByText("E2E First Task").first()).toBeVisible();
});
