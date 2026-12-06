import { expect, test } from "@playwright/test";

import { logIn } from "./flows";

// The driver's demo trip in mock mode: two riders accepted, one seat left, three requests.
const DEMO_TRIP = "/drive/trips/66666666-6666-4666-8666-666666666666";

test("a driver accepts a request and the rider takes the last seat", async ({ page }) => {
  await logIn(page);
  await page.goto(DEMO_TRIP);
  await expect(page.getByRole("heading", { name: "3 pending requests" })).toBeVisible();

  await page.getByRole("button", { name: "Accept Amara" }).click();

  await expect(page.getByText("No seats left")).toBeVisible();
  await expect(page.getByRole("list", { name: "Accepted riders" })).toContainText("Amara");
  await expect(page.getByRole("heading", { name: "2 pending requests" })).toBeVisible();
  // Full now: the others can only be declined.
  await expect(page.getByRole("button", { name: "Accept Ethan" })).toBeDisabled();
});
