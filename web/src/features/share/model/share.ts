import type { components } from "@/shared/api/generated/trips";

export type ShareLink = components["schemas"]["ShareLink"];
export type SharedTrip = components["schemas"]["SharedTrip"];

/** How often the shared page asks for the trip's status. */
export const SHARED_TRIP_REFRESH_MS = 30_000;

/** "8:12 AM". */
export function formatTime(iso: string): string {
  const date = new Date(iso);
  const hours = date.getHours();
  const minutes = String(date.getMinutes()).padStart(2, "0");
  return `${hours % 12 || 12}:${minutes} ${hours < 12 ? "AM" : "PM"}`;
}

/** "8:12 AM" today, "Tue, Dec 8, 8:12 AM" on another day. */
export function formatWhen(iso: string, now: Date): string {
  const date = new Date(iso);
  const sameDay =
    date.getFullYear() === now.getFullYear() && date.getMonth() === now.getMonth() && date.getDate() === now.getDate();
  if (sameDay) return formatTime(iso);
  const day = date.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  return `${day}, ${formatTime(iso)}`;
}

/** "Scheduled", "Under way", "Completed" or "Cancelled". */
export function sharedStatusLabel(trip: SharedTrip): string {
  if (trip.status === "in_progress") return "Under way";
  if (trip.status === "completed") return "Completed";
  if (trip.status === "cancelled") return "Cancelled";
  return "Scheduled";
}

/** The big line on the shared page: whose ride it is and where it stands. */
export function sharedHeadline(trip: SharedTrip): string {
  const where = trip.direction === "to_campus" ? "to campus" : "home from campus";
  if (trip.status === "in_progress") return `${trip.riderFirstName}'s ride ${where} is under way`;
  if (trip.status === "completed") return `${trip.riderFirstName}'s ride ${where} is complete`;
  if (trip.status === "cancelled") return `${trip.riderFirstName}'s ride ${where} was cancelled`;
  return `${trip.riderFirstName} has a ride ${where}`;
}

/** "Black Mazda 3", or undefined when the driver's car isn't known. */
export function carDescription(trip: SharedTrip): string | undefined {
  return trip.vehicle ? `${trip.vehicle.colour} ${trip.vehicle.make} ${trip.vehicle.model}` : undefined;
}

/** The rows on the shared page: where and when the rider is picked up or dropped off, and the campus end. */
export function sharedStops(trip: SharedTrip, now: Date): Array<{ eyebrow: string; label: string; time?: string }> {
  const at = (iso: string | null) => (iso ? `Around ${formatWhen(iso, now)}` : undefined);
  if (trip.direction === "to_campus") {
    return [
      { eyebrow: "Pickup", label: trip.pickupLabel, time: at(trip.plannedPickupAt) },
      { eyebrow: "Arrives at", label: trip.campusLabel, time: at(trip.plannedArrivalAt) },
    ];
  }
  return [
    { eyebrow: "Leaves from", label: trip.campusLabel, time: `At ${formatWhen(trip.departureAt, now)}` },
    { eyebrow: "Drop-off", label: trip.pickupLabel, time: at(trip.plannedPickupAt) },
  ];
}

/** Whether a rider can share a trip: they're on it and it hasn't ended. */
export function canShareTrip(tripStatus: string, riderStatus: string | undefined): boolean {
  if (riderStatus === undefined || riderStatus === "no_show") return false;
  return tripStatus === "scheduled" || tripStatus === "in_progress";
}
