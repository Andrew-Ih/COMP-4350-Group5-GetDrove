import type { components } from "@/shared/api/generated/payments";

/** The driver's earnings (#164, #166): GET /api/payments/earnings and /earnings/trips. */
export type Earnings = components["schemas"]["Earnings"];
export type EarningsTrip = components["schemas"]["EarningsTrip"];
export type EarningsTrips = components["schemas"]["EarningsTrips"];
export type EarningsWeek = components["schemas"]["EarningsWeek"];
export type Period = "term" | "all";

/** Trips per page of the list. */
export const TRIPS_PAGE_SIZE = 8;
/** Weeks shown on the chart: the most recent ones. */
export const CHART_WEEKS = 8;

/** The driver's earnings page. */
export const EARNINGS_HREF = "/drive/earnings";

/** 28640 → "$286.40". */
export function formatMoney(cents: number): string {
  return `$${(cents / 100).toLocaleString("en-CA", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** 4520 → "$45", for chart bars too narrow for cents. */
export function formatWholeDollars(cents: number): string {
  return `$${Math.round(cents / 100).toLocaleString("en-CA")}`;
}

/** A calendar date from the API ("2026-10-09"), as a local date (not midnight UTC). */
export function parseDate(isoDate: string): Date {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year!, month! - 1, day!);
}

/** "2026-10-09" → "Fri, Oct 9". */
export function formatDate(isoDate: string): string {
  return parseDate(isoDate).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

function shortDate(date: Date): string {
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

/** "Fall term 2026 · Sep 2 – Dec 18", or "All time". */
export function periodLine(period: Earnings["period"]): string {
  if (!period.startsOn || !period.endsOn) return period.label;
  return `${period.label} · ${shortDate(parseDate(period.startsOn))} – ${shortDate(parseDate(period.endsOn))}`;
}

/** "Total earned this term", or "Total earned" for all time. */
export function totalTitle(kind: Period): string {
  return kind === "term" ? "Total earned this term" : "Total earned";
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "24 trips · 61 rider seats shared". */
export function tripsLine(earnings: Earnings): string {
  return `${plural(earnings.tripCount, "trip", "trips")} · ${plural(earnings.seatCount, "rider seat", "rider seats")} shared`;
}

/** "2 trips · pays out Fri, Oct 9", or that nothing is waiting. */
export function pendingLine(earnings: Earnings): string {
  if (earnings.pendingCents === 0 || !earnings.nextPayoutOn) return "Nothing waiting to be paid out";
  return `${plural(earnings.pendingTripCount, "trip", "trips")} · pays out ${formatDate(earnings.nextPayoutOn)}`;
}

/** Whether `today` falls in the week starting on `weekStart` (a Monday). */
export function isThisWeek(weekStart: string, today: Date = new Date()): boolean {
  const start = parseDate(weekStart);
  const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 7);
  return today >= start && today < end;
}

/** "Sep 7", or "This week". */
export function weekLabel(weekStart: string, today: Date = new Date()): string {
  return isThisWeek(weekStart, today) ? "This week" : shortDate(parseDate(weekStart));
}

/** The most recent weeks, for the chart. */
export function chartWeeks(weeks: readonly EarningsWeek[]): EarningsWeek[] {
  return weeks.slice(-CHART_WEEKS);
}

/** The best week's amount, or 0. */
export function bestWeek(weeks: readonly EarningsWeek[]): number {
  return weeks.reduce((best, week) => Math.max(best, week.amountCents), 0);
}

/** A bar's height as a percentage of the tallest, at least a sliver when it's not 0. */
export function barHeight(amountCents: number, maxCents: number): number {
  if (amountCents <= 0 || maxCents <= 0) return 0;
  return Math.max(3, Math.round((amountCents / maxCents) * 100));
}

/** "To campus · 7:35 AM" or "From campus · 4:30 PM". */
export function tripLine(trip: EarningsTrip): string {
  const at = new Date(trip.departureAt);
  const hours = at.getHours();
  const time = `${hours % 12 || 12}:${String(at.getMinutes()).padStart(2, "0")} ${hours < 12 ? "AM" : "PM"}`;
  return `${trip.direction === "to_campus" ? "To campus" : "From campus"} · ${time}`;
}

/** "Fri, Oct 2", in the driver's time zone. */
export function tripDate(trip: EarningsTrip): string {
  return new Date(trip.departureAt).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

/** "3 riders", "1 rider". */
export function ridersLine(count: number): string {
  return plural(count, "rider", "riders");
}

/** "9–16 of 61": which trips a page shows, counting from 1. `before` is how many earlier pages showed. */
export function pageRange(before: number, shown: number, total: number): string {
  if (shown === 0) return `0 of ${total}`;
  return `${before + 1}–${before + shown} of ${total}`;
}
