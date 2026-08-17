import { expect, test } from "@playwright/test";

test("homepage renders the product name and new project action", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "口播视频生产工作台" })).toBeVisible();
  await expect(page.getByRole("button", { name: "新建项目" })).toBeVisible();
});
