import { expect, test, type Page } from "@playwright/test";

async function expectPageToFit(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}

test("mobile workspace keeps navigation and task controls accessible", async ({
  page,
}) => {
  const baseUrl = process.env.E2E_BASE_URL ?? "http://localhost:5173";
  const suffix = Date.now();
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(`${baseUrl}/register`);
  await page.getByLabel("Full name").fill("Mobile Reviewer");
  await page.getByLabel("Work email").fill(`mobile-${suffix}@example.com`);
  await page.getByLabel("Password (min 8 chars)").fill("Password123!");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Organisation name").fill("Mobile workspace");
  await page.getByRole("button", { name: "Create organisation" }).click();

  const menu = page.getByRole("button", { name: "Open navigation" });
  await menu.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await menu.click();
  await dialog.getByRole("link", { name: "Team" }).click();
  await expect(page.getByRole("cell", { name: "Active" })).toBeInViewport();
  await expectPageToFit(page);

  await menu.click();
  await dialog.getByRole("link", { name: "Projects" }).click();
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByLabel("Project name").fill("Mobile release");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.getByRole("link", { name: /Mobile release/ }).click();
  const title = "Review " + "a".repeat(100);
  await page.getByLabel("New task title").fill(title);
  await page.getByRole("button", { name: "Add task" }).click();
  const task = page.getByRole("button", { name: title });
  await task.click();
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel("Predecessor task")).toBeInViewport();
  await expectPageToFit(page);
  await page.keyboard.press("Escape");
  await expect(task).toBeFocused();
  const status = page.getByLabel(`Status for ${title}`);
  await status.selectOption("in_progress");
  await expect(status).toHaveValue("in_progress");

  await page.getByRole("button", { name: /AI breakdown/i }).click();
  await expect(dialog.getByLabel("Project requirement")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /Activity log/i }).click();
  await page.locator("summary").first().click();
  await expectPageToFit(page);

  await page.setViewportSize({ width: 768, height: 1024 });
  await menu.click();
  await dialog.getByRole("link", { name: /Skills/ }).click();
  await expect(page.getByLabel("Mon", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Sun", { exact: true })).toBeInViewport();
  await expectPageToFit(page);
});
