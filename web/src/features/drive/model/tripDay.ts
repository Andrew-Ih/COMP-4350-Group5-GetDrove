import type { components } from "@/shared/api/generated/trips";

import { formatClock, formatDay, type Trip } from "./postTrip";

/** The trip on its day (#156): GET /api/trips/{id}/day and every trip-day action. */
export type TripDay = components["schemas"]["TripDay"];
export type TripDayPassenger = components["schemas"]["TripDayPassenger"];
export type PassengerAction = "picked_up" | "no_show";

/** The driver's in-trip page for one of their trips (#157). */
export function tripDayHref(tripId: string): string {
  return `/drive/trips/${tripId}/day`;
}

/** How long before departure the trip's page offers the trip day. */
export const TRIP_DAY_LINK_HOURS = 12;

/**
 * The link from the trip's page to its trip day: from 12 hours before departure, while it's
 * under way, and afterwards for the summary. None for a cancelled trip or one further off.
 */
export function tripDayLink(trip: Pick<Trip, "status" | "departureAt">, now: Date): string | undefined {
  if (trip.status === "in_progress") return "Continue your trip";
  if (trip.status === "completed") return "Trip summary";
  if (trip.status !== "scheduled") return undefined;
  const hoursAway = (new Date(trip.departureAt).getTime() - now.getTime()) / 3_600_000;
  return hoursAway <= TRIP_DAY_LINK_HOURS ? "Start your trip" : undefined;
}

/** "Not started", "Under way" or "Completed". */
export function statusLabel(day: TripDay): string {
  if (day.status === "in_progress") return "Under way";
  if (day.status === "completed") return "Completed";
  return "Not started";
}

/** The driver can start from `canStartFrom` (30 minutes before departure) until it's started. */
export function canStart(day: TripDay, now: Date): boolean {
  return day.status === "scheduled" && now.getTime() >= new Date(day.canStartFrom).getTime();
}

/** "You can start from 7:05 AM", or from "Tue, Oct 20 at 7:05 AM" on another day. */
export function startHint(day: TripDay, now: Date): string {
  const from = new Date(day.canStartFrom);
  const sameDay = from.toDateString() === now.toDateString();
  const time = formatClock(day.canStartFrom);
  return sameDay ? `You can start from ${time}.` : `You can start from ${formatDay(day.canStartFrom)} at ${time}.`;
}

/** Every rider is marked, so the trip can be completed. A trip with no riders can be too. */
export function allMarked(day: TripDay): boolean {
  return day.passengers.every((p) => p.status !== "waiting");
}

/** How many riders are still to be picked up. */
export function waitingCount(day: TripDay): number {
  return day.passengers.filter((p) => p.status === "waiting").length;
}

/** "Pickup 7:52 AM" going to campus, "Drop-off 4:48 PM" leaving it, or just the word. */
export function plannedLine(day: TripDay, passenger: TripDayPassenger): string {
  const word = day.direction === "to_campus" ? "Pickup" : "Drop-off";
  return passenger.plannedPickupAt ? `${word} ${formatClock(passenger.plannedPickupAt)}` : word;
}

/** "Picked up 7:53 AM", "No-show", or "Waiting". */
export function passengerStatusLine(passenger: TripDayPassenger): string {
  if (passenger.status === "picked_up") {
    return passenger.markedAt ? `Picked up ${formatClock(passenger.markedAt)}` : "Picked up";
  }
  if (passenger.status === "no_show") return "No-show";
  return "Waiting";
}

/** "2 picked up · 1 no-show", for the finished trip. */
export function outcomeLine(day: TripDay): string {
  const picked = day.passengers.filter((p) => p.status === "picked_up").length;
  const noShows = day.passengers.filter((p) => p.status === "no_show").length;
  const parts = [`${picked} picked up`];
  if (noShows > 0) parts.push(`${noShows} ${noShows === 1 ? "no-show" : "no-shows"}`);
  return parts.join(" · ");
}

/** What a failed trip-day action means for the driver, by the contract's codes. */
export function actionError(code: string, day: TripDay | undefined): string {
  switch (code) {
    case "too_early_to_start":
      return day ? startHint(day, new Date()) : "It's too early to start this trip.";
    case "trip_not_startable":
      return "This trip has already started, finished or been cancelled.";
    case "trip_not_in_progress":
      return "The trip isn't under way. Start it first.";
    case "passenger_already_marked":
      return "That rider was already marked. The list has been updated.";
    case "passengers_not_marked":
      return "Mark every rider as picked up or a no-show first.";
    case "network_error":
      return "Check your connection and try again.";
    default:
      return "Something went wrong. Please try again.";
  }
}
