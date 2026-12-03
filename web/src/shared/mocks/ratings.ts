import { delay, http, HttpResponse } from "msw";

import type { components as Accounts } from "@/shared/api/generated/accounts";

import { maya } from "./data";
import { DEMO_TRIP_ID } from "./requests";
import { RIDER_DEMO_TRIP_ID, riderDemoCompleted } from "./riderTripDay";
import { driverDemoCompleted } from "./tripDay";

/**
 * Mock API for rating the other people on a trip (#169): GET /api/accounts/ratings/pending
 * and POST /api/accounts/ratings, matching the Accounts contract. Like the real list, only
 * completed trips are in it: Priya, her driver last week, from the start; Andrew, her
 * driver on the rider demo trip, once that trip completes (about 90 s after the app loads);
 * and Liam and Noor once she completes the driver demo trip. Riders rate their driver and
 * the driver rates each rider. Rating someone takes them off the list; rating them again
 * is a 409 already_rated.
 *   /trips, /drive/trips/66666666-6666-4666-8666-666666666666/day, /ride/trip/77777777-7777-4777-8777-777777777777/day
 */

type PendingRating = Accounts["schemas"]["PendingRating"];
type RateRequest = Accounts["schemas"]["RateRequest"];

export const PRIYA_TRIP_ID = "88888888-8888-4888-8888-888888888888";
const DAY = 86_400_000;

function today(hour: number, minute: number, daysAgo = 0): string {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate() - daysAgo, hour, minute).toISOString();
}

function initialPending(): PendingRating[] {
  const item = (tripId: string, departureAt: string, rateeId: string, rateeFirstName: string, rateeRole: "driver" | "rider") => ({
    tripId,
    departureAt,
    direction: "to_campus" as const,
    rateeId,
    rateeFirstName,
    rateeRole,
    closesAt: new Date(new Date(departureAt).getTime() + 7 * DAY).toISOString(),
  });
  return [
    item(RIDER_DEMO_TRIP_ID, today(7, 50), "d0d0d0d0-0000-4000-8000-000000000001", "Andrew", "driver"),
    item(DEMO_TRIP_ID, today(7, 35), "b1b1b1b1-0000-4000-8000-000000000004", "Liam", "rider"),
    item(DEMO_TRIP_ID, today(7, 35), "b1b1b1b1-0000-4000-8000-000000000005", "Noor", "rider"),
    item(PRIYA_TRIP_ID, today(7, 52, 6), "c2c2c2c2-0000-4000-8000-000000000002", "Priya", "driver"),
  ];
}

let pending = initialPending();
const rated = new Set<string>();

/** For tests: everyone back on the list. */
export function resetMockRatings() {
  pending = initialPending();
  rated.clear();
}

function problem(status: number, code: string, detail: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, detail, instance: "/ratings", code, requestId: "mock" },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

export const ratingHandlers = [
  http.get("*/api/accounts/ratings/pending", async () => {
    await delay(150);
    const completed = (p: PendingRating) =>
      p.tripId === RIDER_DEMO_TRIP_ID ? riderDemoCompleted() : p.tripId === DEMO_TRIP_ID ? driverDemoCompleted() : true;
    return HttpResponse.json({ items: pending.filter(completed) });
  }),

  http.post("*/api/accounts/ratings", async ({ request }) => {
    await delay(300);
    const body = (await request.json()) as RateRequest;
    const key = `${body.tripId}:${body.rateeId}`;
    if (body.rateeId === maya.id) return problem(422, "cannot_rate_self", "You can't rate yourself");
    if (!Number.isInteger(body.stars) || body.stars < 1 || body.stars > 5) return problem(422, "invalid_input", "Invalid input");
    if (rated.has(key)) return problem(409, "already_rated", "You've already rated them for this trip");
    const entry = pending.find((p) => `${p.tripId}:${p.rateeId}` === key);
    if (!entry) return problem(403, "not_on_trip", "You weren't on this trip with them");
    if (entry.tripId === RIDER_DEMO_TRIP_ID ? !riderDemoCompleted() : entry.tripId === DEMO_TRIP_ID && !driverDemoCompleted()) {
      return problem(409, "trip_not_completed", "The trip isn't complete yet");
    }
    pending = pending.filter((p) => `${p.tripId}:${p.rateeId}` !== key);
    rated.add(key);
    return HttpResponse.json(
      {
        id: crypto.randomUUID(),
        tripId: body.tripId,
        rateeId: body.rateeId,
        stars: body.stars,
        comment: body.comment ?? null,
        createdAt: new Date().toISOString(),
        visibleFrom: null,
      },
      { status: 201 },
    );
  }),
];
