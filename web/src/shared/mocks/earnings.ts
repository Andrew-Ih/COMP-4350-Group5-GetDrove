import { http, HttpResponse } from "msw";

import type { components as Payments } from "@/shared/api/generated/payments";

/**
 * Mock API for the driver's earnings (#164, #166): GET /api/payments/earnings and
 * /earnings/trips, matching the Payments contract. Maya drove to campus every weekday
 * from the start of the Fall term until yesterday, plus a few summer trips that only
 * show under "All time". Trips from the last 7 days are pending and pay out next
 * Friday; older ones are settled. The totals and the weeks add up from the trips.
 *   /drive/earnings
 */

type Earnings = Payments["schemas"]["Earnings"];
type EarningsTrip = Payments["schemas"]["EarningsTrip"];

const TERM = { label: "Fall term 2026", startsOn: "2026-09-02", endsOn: "2026-12-18" };
const SUMMER_TRIPS = 6;
const DAY = 86_400_000;

const isoDate = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());
const monday = (date: Date) => {
  const day = startOfDay(date);
  return new Date(day.getFullYear(), day.getMonth(), day.getDate() - ((day.getDay() + 6) % 7));
};

/** The next Friday after today: when pending trips pay out. */
function nextFriday(today: Date): Date {
  const day = startOfDay(today);
  const ahead = (5 - day.getDay() + 7) % 7 || 7;
  return new Date(day.getFullYear(), day.getMonth(), day.getDate() + ahead);
}

function allTrips(today = new Date()): EarningsTrip[] {
  const termStart = new Date(2026, 8, 2);
  const firstSummer = new Date(2026, 7, 3);
  const payout = isoDate(nextFriday(today));
  const trips: EarningsTrip[] = [];
  const add = (day: Date, n: number) => {
    const riders = 2 + (n % 2);
    const departure = new Date(day.getFullYear(), day.getMonth(), day.getDate(), 7, 35);
    const pending = today.getTime() - departure.getTime() < 7 * DAY;
    trips.push({
      tripId: `e0e0e0e0-0000-4000-8000-${String(n).padStart(12, "0")}`,
      departureAt: departure.toISOString(),
      direction: "to_campus",
      riderCount: riders,
      amountCents: riders * 360 + (n % 5) * 20,
      status: pending ? "pending" : "settled",
      settlesOn: pending ? payout : null,
    });
  };
  let n = 0;
  for (let i = 0; i < SUMMER_TRIPS; i += 1) add(new Date(firstSummer.getTime() + i * 2 * DAY), n++);
  for (let day = termStart; day < startOfDay(today); day = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1)) {
    if (day.getDay() !== 0 && day.getDay() !== 6) add(day, n++);
  }
  return trips.reverse(); // most recent first
}

function inPeriod(trip: EarningsTrip, period: string): boolean {
  return period !== "term" || isoDate(new Date(trip.departureAt)) >= TERM.startsOn;
}

function earnings(period: "term" | "all", today = new Date()): Earnings {
  const trips = allTrips(today).filter((t) => inPeriod(t, period));
  const pending = trips.filter((t) => t.status === "pending");
  const sum = (list: EarningsTrip[]) => list.reduce((total, t) => total + t.amountCents, 0);
  const first = period === "term" ? new Date(2026, 8, 2) : new Date(trips.at(-1)?.departureAt ?? today);
  const weeks: Earnings["weeks"] = [];
  for (let week = monday(first); week <= today; week = new Date(week.getFullYear(), week.getMonth(), week.getDate() + 7)) {
    const end = new Date(week.getFullYear(), week.getMonth(), week.getDate() + 7);
    const amountCents = sum(trips.filter((t) => new Date(t.departureAt) >= week && new Date(t.departureAt) < end));
    weeks.push({ weekStart: isoDate(week), amountCents });
  }
  return {
    period: period === "term" ? { kind: "term", ...TERM } : { kind: "all", label: "All time", startsOn: null, endsOn: null },
    currency: "CAD",
    totalCents: sum(trips),
    pendingCents: sum(pending),
    settledCents: sum(trips) - sum(pending),
    tripCount: trips.length,
    seatCount: trips.reduce((total, t) => total + t.riderCount, 0),
    pendingTripCount: pending.length,
    nextPayoutOn: pending.length > 0 ? isoDate(nextFriday(today)) : null,
    weeks,
  };
}

const periodOf = (url: URL) => (url.searchParams.get("period") === "all" ? "all" : "term");

export const earningsHandlers = [
  http.get("*/api/payments/earnings", ({ request }) => HttpResponse.json(earnings(periodOf(new URL(request.url))))),

  http.get("*/api/payments/earnings/trips", ({ request }) => {
    const url = new URL(request.url);
    const limit = Number(url.searchParams.get("limit") ?? 20);
    const start = Number(url.searchParams.get("cursor") ?? 0);
    const trips = allTrips().filter((t) => inPeriod(t, periodOf(url)));
    const items = trips.slice(start, start + limit);
    const next = start + limit < trips.length ? String(start + limit) : null;
    return HttpResponse.json({ items, nextCursor: next } satisfies Payments["schemas"]["EarningsTrips"]);
  }),
];
