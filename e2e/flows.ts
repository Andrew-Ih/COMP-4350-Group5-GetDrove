import { expect, type Page } from "@playwright/test";

import { nextWeekdayMorning } from "./winnipeg-time";

/**
 * Helpers for the browser flow tests (#435). They run against the app built in mock mode
 * (NEXT_PUBLIC_API_MOCKING=enabled), where the API is answered in the browser by the mocks in
 * web/src/shared/mocks. Any @myumanitoba.ca email and password logs in as Maya, a rider who
 * is also an approved driver. The mocks keep their state in the page, so a test stays on one
 * page load once it starts changing things.
 */

/** Logs in as the mock student and waits for the ride page. */
export async function logIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("UofM email").fill("maya@myumanitoba.ca");
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/ride(\?|$)/);
}

/** A search for a ride to campus from Osborne Village, 8 AM on the next weekday. */
export function searchUrl() {
  const search = new URLSearchParams({ lat: "49.87680", lng: "-97.14380", direction: "to_campus", time: nextWeekdayMorning() });
  return `/ride/results?${search}`;
}
