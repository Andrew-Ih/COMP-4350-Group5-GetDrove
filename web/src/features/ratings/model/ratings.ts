import type { ApiError } from "@/shared/api";
import type { components } from "@/shared/api/generated/accounts";

export type PendingRating = components["schemas"]["PendingRating"];
export type RateRequest = components["schemas"]["RateRequest"];
export type Rating = components["schemas"]["Rating"];

export const MAX_COMMENT_LENGTH = 500;

const STAR_LABELS = ["Poor", "Not great", "Okay", "Great", "Excellent"] as const;

/** "Great" for 4 stars: shown under the stars once some are chosen. */
export function starLabel(stars: number): string {
  return STAR_LABELS[stars - 1] ?? "";
}

/** "How was your ride with Andrew?" for the driver, "How was Liam as a rider?" for a rider. */
export function rateQuestion(pending: PendingRating): string {
  return pending.rateeRole === "driver"
    ? `How was your ride with ${pending.rateeFirstName}?`
    : `How was ${pending.rateeFirstName} as a rider?`;
}

/** "Your driver" or "Rider". */
export function rateeRoleLabel(pending: PendingRating): string {
  return pending.rateeRole === "driver" ? "Your driver" : "Rider";
}

/** "Tue, Dec 1 · To campus". */
export function tripLine(pending: PendingRating): string {
  const day = new Date(pending.departureAt).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  return `${day} · ${pending.direction === "to_campus" ? "To campus" : "From campus"}`;
}

/** The pending ratings for one trip, or all of them. */
export function forTrip(items: PendingRating[], tripId: string | undefined): PendingRating[] {
  return tripId ? items.filter((item) => item.tripId === tripId) : items;
}

/** A stable key for one person on one trip. */
export function pendingKey(pending: PendingRating): string {
  return `${pending.tripId}:${pending.rateeId}`;
}

/** What to say when POST /ratings is refused. */
export function rateErrorMessage(error: ApiError, pending: PendingRating): string {
  switch (error.code) {
    case "already_rated":
      return `You've already rated ${pending.rateeFirstName} for this trip.`;
    case "rating_closed":
      return "Ratings close 7 days after the trip, so this one can't be rated any more.";
    case "trip_not_completed":
      return "You can rate once the trip is complete.";
    case "not_on_trip":
      return `You weren't on this trip with ${pending.rateeFirstName}.`;
    default:
      return error.problem.detail ?? "We couldn't send your rating. Try again.";
  }
}
