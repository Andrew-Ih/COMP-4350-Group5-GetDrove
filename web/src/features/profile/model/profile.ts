import type { components } from "@/shared/api/generated/accounts";

export type PublicProfile = components["schemas"]["PublicProfile"];

/** "4.7 from 9 ratings", or "No ratings yet". */
export function ratingLine(profile: PublicProfile): string {
  if (profile.rating === null) return "No ratings yet";
  return `${profile.rating.toFixed(1)} from ${profile.ratingCount} ${profile.ratingCount === 1 ? "rating" : "ratings"}`;
}

/** "1 no-show", "0 no-shows". */
export function countLabel(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

/** What the no-show count means for the student. */
export function noShowNote(count: number): string {
  if (count === 0) return "You've made every pickup you were accepted for. Drivers see this on your requests.";
  return "Drivers see this on your requests, and repeat no-shows can stop them being auto-accepted. Each one was charged its full share.";
}

/** What the late-cancellation count means for a driver. */
export function lateCancellationNote(count: number): string {
  if (count === 0) return "You haven't cancelled a trip less than an hour before it left. Riders see this on your trips.";
  return "Trips you cancelled less than an hour before departure. Riders see this on your trips.";
}
