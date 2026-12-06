import { expect, test } from "@playwright/test";

import { logIn, searchUrl } from "./flows";

/**
 * The main flow (#435): a rider asks for a seat, the driver accepts, and the rider sees it
 * on the trip page and in the bell. In mock mode Priya's trip accepts a request after two
 * status checks, about 20 seconds.
 */
test("a rider asks for a seat, the driver accepts, and the rider sees it", async ({ page }) => {
  await logIn(page);
  await page.goto(searchUrl());
  await expect(page.getByRole("heading", { level: 1, name: /^\d+ trips? / })).toBeVisible();

  // The results list each trip as a choice; the chosen one gets the "See trip" link.
  await page.getByRole("radio", { name: /\$4\.20 your share/ }).click();
  await page.getByRole("link", { name: "See trip · $4.20" }).click();
  await expect(page.getByRole("heading", { name: "Priya" })).toBeVisible();

  // The map is drawn in a real browser (WebGL), with the trip's route split at the pickup.
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  await expect(page.getByRole("list", { name: "Map key" })).toContainText("Your ride");

  await page.getByRole("button", { name: /^Request seat/ }).click();
  await expect(page.getByText("Request sent")).toBeVisible();
  await expect(page.getByText("you're only charged if they accept", { exact: false })).toBeVisible();

  await expect(page.getByText("You're in")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText(/Look for a Grey Honda Civic, plate/)).toBeVisible();

  await page.getByRole("button", { name: /^Notifications, \d+ unread$/ }).click();
  await expect(page.getByRole("dialog", { name: "Notifications" })).toContainText("Priya accepted your request");
});

test("a rider without a card is sent to add one", async ({ page }) => {
  await logIn(page);
  await page.goto(searchUrl());

  // Jordan's trip answers 409 card_required in mock mode.
  await page.getByRole("radio", { name: /\$4\.40 your share/ }).click();
  await page.getByRole("link", { name: "See trip · $4.40" }).click();
  await expect(page.getByRole("heading", { name: "Jordan" })).toBeVisible();
  await page.getByRole("button", { name: /^Request seat/ }).click();

  // Next.js announces page changes in its own role="alert" element, so pick ours by its text.
  const alert = page.getByRole("alert").filter({ hasText: "Add a card first" });
  await expect(alert).toBeVisible();
  await expect(alert.getByRole("link", { name: "Add a card" })).toHaveAttribute("href", /^\/account\/card\?next=/);
});
