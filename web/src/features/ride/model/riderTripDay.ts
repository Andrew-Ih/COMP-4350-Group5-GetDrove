import type { TripDay, TripDayPassenger } from "@/features/drive";

import { formatClock } from "./results";

/** The rider's screen on the day of a trip they have a seat on (#162). */
export function riderTripDayHref(tripId: string): string {
  return `/ride/trip/${tripId}/day`;
}

/** How long before departure an accepted rider's trip page offers the trip day. */
export const TRIP_DAY_LINK_HOURS = 12;

/**
 * The link from an accepted rider's trip page to the trip day: from 12 hours before
 * departure, while it's under way, and afterwards. None for a cancelled trip or one further off.
 */
export function riderTripDayLink(trip: { status: string; departureAt: string }, now: Date): string | undefined {
  if (trip.status === "in_progress") return "Follow your trip";
  if (trip.status === "completed") return "Trip summary";
  if (trip.status !== "scheduled") return undefined;
  const hoursAway = (new Date(trip.departureAt).getTime() - now.getTime()) / 3_600_000;
  return hoursAway <= TRIP_DAY_LINK_HOURS ? "Your trip today" : undefined;
}

/** The rider's own entry: a rider's trip day only carries theirs. None for the driver's view. */
export function myEntry(day: TripDay): TripDayPassenger | undefined {
  return day.viewerRole === "rider" ? day.passengers[0] : undefined;
}

/** "Scheduled", "Under way" or "Completed". */
export function riderStatusLabel(day: TripDay): string {
  if (day.status === "in_progress") return "Under way";
  if (day.status === "completed") return "Completed";
  return "Scheduled";
}

export type Headline = { title: string; text: string };

/**
 * The big line at the top: what the rider should do now. Times are planned, not live
 * tracking (#159), so it never says how far away the car is.
 */
export function headline(day: TripDay, me: TripDayPassenger | undefined): Headline {
  const driver = day.driver.firstName;
  const toCampus = day.direction === "to_campus";
  const meetAt = toCampus ? (me?.pickupLabel ?? "your pickup point") : day.campusLabel;

  if (me?.status === "no_show") {
    return {
      title: "You were marked as a no-show",
      text: `${driver} marked you as not at the pickup point. No-shows are charged their full share.`,
    };
  }
  if (day.status === "completed") {
    return {
      title: "Trip complete",
      text: `${day.completedAt ? `Finished at ${formatClock(day.completedAt)}. ` : ""}Thanks for riding with ${driver}. Your share will be charged to your card.`,
    };
  }
  if (day.status === "in_progress" && me?.status === "picked_up") {
    if (toCampus) {
      return {
        title: "On your way",
        text: day.plannedArrivalAt
          ? `Arriving at ${day.campusLabel} around ${formatClock(day.plannedArrivalAt)}.`
          : `Heading to ${day.campusLabel}.`,
      };
    }
    return {
      title: "On your way",
      text: me.plannedPickupAt
        ? `Drop-off at ${me.pickupLabel} around ${formatClock(me.plannedPickupAt)}.`
        : `Heading to ${me.pickupLabel}.`,
    };
  }
  if (day.status === "in_progress") {
    const planned = toCampus && me?.plannedPickupAt ? ` Planned pickup ${formatClock(me.plannedPickupAt)}.` : "";
    return { title: `${driver} is on the way`, text: `Head to ${meetAt} now.${planned}` };
  }
  const time = toCampus && me?.plannedPickupAt ? me.plannedPickupAt : day.departureAt;
  return {
    title: toCampus && me?.plannedPickupAt ? `Pickup at ${formatClock(time)}` : `Departs ${formatClock(time)}`,
    text: `Be at ${meetAt} a few minutes early. This page updates when ${driver} starts the trip.`,
  };
}

export type Stop = { kind: "pickup" | "dropoff"; eyebrow: string; label: string };

/** Where the rider gets in and out, with the planned times. */
export function stops(day: TripDay, me: TripDayPassenger | undefined): Stop[] {
  const at = (word: string, iso: string | null | undefined) => (iso ? `${word} · ${formatClock(iso)}` : word);
  const myPoint = me?.pickupLabel ?? "Your pickup point";
  if (day.direction === "to_campus") {
    return [
      { kind: "pickup", eyebrow: at("Pickup", me?.plannedPickupAt), label: myPoint },
      { kind: "dropoff", eyebrow: at("Drop-off", day.plannedArrivalAt), label: day.campusLabel },
    ];
  }
  return [
    { kind: "pickup", eyebrow: at("Pickup", day.departureAt), label: day.campusLabel },
    { kind: "dropoff", eyebrow: at("Drop-off", me?.plannedPickupAt), label: myPoint },
  ];
}

/** "Blue Toyota Corolla", or nothing if the driver has no saved car. */
export function carLine(day: TripDay): string | undefined {
  const car = day.driver.vehicle;
  return car ? `${car.colour} ${car.make} ${car.model}` : undefined;
}
