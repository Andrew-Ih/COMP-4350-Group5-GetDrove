import { delay, http, HttpResponse } from "msw";

import type { components as Trips } from "@/shared/api/generated/trips";

import { DEMO_TRIP_ID } from "./requests";

/**
 * Mock API for the trip day (#156, #157), matching GET /api/trips/{id}/day and the start,
 * picked-up, no-show and complete actions, with the contract's rules and error codes.
 *
 * The demo trip (the one in requests.ts, with Liam and Noor accepted) leaves 20 minutes
 * after the mock starts, so it can be started straight away (from 30 minutes before):
 *   /drive/trips/66666666-6666-4666-8666-666666666666/day
 * Reloading the page keeps its state; restarting the mock (a full reload of the app)
 * resets it. Any other trip answers 404 `trip_not_found`.
 */

type TripDay = Trips["schemas"]["TripDay"];
type Passenger = Trips["schemas"]["TripDayPassenger"];

const MINUTE = 60_000;

function demoDay(): TripDay {
  const departure = Date.now() + 20 * MINUTE;
  const iso = (offsetMinutes: number) => new Date(departure + offsetMinutes * MINUTE).toISOString();
  const passenger = (requestId: string, firstName: string, label: string, order: number, plannedOffset: number): Passenger => ({
    requestId,
    riderId: `r-${firstName.toLowerCase()}`,
    firstName,
    pickupLabel: label,
    pickupOrder: order,
    plannedPickupAt: iso(plannedOffset),
    status: "waiting",
    markedAt: null,
  });
  return {
    tripId: DEMO_TRIP_ID,
    status: "scheduled",
    direction: "to_campus",
    departureAt: iso(0),
    canStartFrom: iso(-30),
    startedAt: null,
    completedAt: null,
    plannedArrivalAt: iso(24),
    campusLabel: "University Centre",
    driver: { id: "7a0c8d8e-3c38-4a5e-9a59-1d1f0b7f6b11", firstName: "Maya", rating: 4.8, vehicle: { make: "Toyota", model: "Corolla", colour: "Blue", plate: "GDMAYA1" } },
    passengers: [
      passenger("a1a1a1a1-0000-4000-8000-000000000004", "Liam", "Osborne St & Grant Ave", 1, 9),
      passenger("a1a1a1a1-0000-4000-8000-000000000005", "Noor", "Pembina Hwy & Bishop Grandin Blvd", 2, 14),
    ],
    passengerCount: 2,
    viewerRole: "driver",
  };
}

let day = demoDay();

/** Starts the demo trip day over, for tests. */
/** Whether the driver demo trip has been completed (its riders can then be rated). */
export function driverDemoCompleted(): boolean {
  return day.status === "completed";
}

export function resetTripDay() {
  day = demoDay();
}

function problem(status: number, code: string, detail: string, instance: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, detail, instance, code, requestId: "mock" },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

const notFound = (instance: string) => problem(404, "trip_not_found", "No trip with this ID", instance);

function mark(tripId: string, requestId: string, status: "picked_up" | "no_show", instance: string) {
  if (tripId !== DEMO_TRIP_ID) return notFound(instance);
  const passenger = day.passengers.find((p) => p.requestId === requestId);
  if (!passenger) return problem(404, "passenger_not_found", "No accepted request with this ID on the trip", instance);
  if (day.status !== "in_progress") return problem(409, "trip_not_in_progress", "The trip isn't under way", instance);
  if (passenger.status !== "waiting") return problem(409, "passenger_already_marked", "The rider was already marked", instance);
  day = {
    ...day,
    passengers: day.passengers.map((p) => (p.requestId === requestId ? { ...p, status, markedAt: new Date().toISOString() } : p)),
  };
  return HttpResponse.json(day);
}

export const tripDayHandlers = [
  http.get("*/api/trips/:tripId/day", async ({ params }) => {
    await delay(150);
    const instance = `/api/trips/${String(params.tripId)}/day`;
    return params.tripId === DEMO_TRIP_ID ? HttpResponse.json(day) : notFound(instance);
  }),

  http.post("*/api/trips/:tripId/start", async ({ params }) => {
    await delay(300);
    const instance = `/api/trips/${String(params.tripId)}/start`;
    if (params.tripId !== DEMO_TRIP_ID) return notFound(instance);
    if (day.status !== "scheduled") return problem(409, "trip_not_startable", "The trip has already started", instance);
    if (Date.now() < new Date(day.canStartFrom).getTime()) {
      return problem(409, "too_early_to_start", "Too early to start the trip", instance);
    }
    day = { ...day, status: "in_progress", startedAt: new Date().toISOString() };
    return HttpResponse.json(day);
  }),

  http.post("*/api/trips/:tripId/passengers/:requestId/picked-up", async ({ params }) => {
    await delay(300);
    const instance = `/api/trips/${String(params.tripId)}/passengers/${String(params.requestId)}/picked-up`;
    return mark(String(params.tripId), String(params.requestId), "picked_up", instance);
  }),

  http.post("*/api/trips/:tripId/passengers/:requestId/no-show", async ({ params }) => {
    await delay(300);
    const instance = `/api/trips/${String(params.tripId)}/passengers/${String(params.requestId)}/no-show`;
    return mark(String(params.tripId), String(params.requestId), "no_show", instance);
  }),

  http.post("*/api/trips/:tripId/complete", async ({ params }) => {
    await delay(300);
    const instance = `/api/trips/${String(params.tripId)}/complete`;
    if (params.tripId !== DEMO_TRIP_ID) return notFound(instance);
    if (day.status !== "in_progress") return problem(409, "trip_not_in_progress", "The trip isn't under way", instance);
    if (day.passengers.some((p) => p.status === "waiting")) {
      return problem(409, "passengers_not_marked", "Some riders aren't marked yet", instance);
    }
    day = { ...day, status: "completed", completedAt: new Date().toISOString() };
    return HttpResponse.json(day);
  }),
];
