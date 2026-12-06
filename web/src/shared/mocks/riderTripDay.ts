import { delay, http, HttpResponse } from "msw";

import type { components as Routing } from "@/shared/api/generated/routing";
import type { components as Trips } from "@/shared/api/generated/trips";

import { maya } from "./data";

/**
 * Mock API for the rider's trip day (#162): a trip where Maya (the mock user) has a seat
 * with Andrew. It plays out on its own, one step every 30 seconds after the mock starts:
 * scheduled → Andrew starts → Maya is picked up → completed. The page refreshes every
 * 15 seconds, so open it and watch:
 *   /ride/trip/77777777-7777-4777-8777-777777777777/day
 * Restarting the mock (a full reload of the app) starts it over.
 *
 * Its trip day, Maya's request and the route answer here, before the other mocks, which
 * don't know this trip.
 */

type TripDay = Trips["schemas"]["TripDay"];
type SeatRequest = Trips["schemas"]["SeatRequest"];
type SharedTrip = Trips["schemas"]["SharedTrip"];
type RouteFeature = Routing["schemas"]["RouteFeature"];

export const RIDER_DEMO_TRIP_ID = "77777777-7777-4777-8777-777777777777";
export const RIDER_DEMO_REQUEST_ID = "a7a7a7a7-0000-4000-8000-000000000001";

/** How long each step of the demo lasts. */
export const RIDER_DEMO_STEP_MS = 30_000;

const MINUTE = 60_000;
const PICKUP = { label: "Osborne St & River Ave", lat: 49.8772, lng: -97.1435 };
const CAMPUS = { lat: 49.8075, lng: -97.1366 };

let startedAt = Date.now();

/** Starts the demo over from now (or from `at`), for tests. */
export function resetRiderTripDay(at = Date.now()) {
  startedAt = at;
}

/** 0 scheduled, 1 started, 2 picked up, 3 completed. */
function step(): number {
  return Math.min(3, Math.floor((Date.now() - startedAt) / RIDER_DEMO_STEP_MS));
}

/** Whether the rider demo trip has completed (its driver can then be rated). */
export function riderDemoCompleted(): boolean {
  return step() === 3;
}

function riderDay(): TripDay {
  const departure = startedAt + 10 * MINUTE;
  const iso = (offsetMinutes: number) => new Date(departure + offsetMinutes * MINUTE).toISOString();
  const now = step();
  const stepAt = (n: number) => new Date(startedAt + n * RIDER_DEMO_STEP_MS).toISOString();
  return {
    tripId: RIDER_DEMO_TRIP_ID,
    status: now === 0 ? "scheduled" : now === 3 ? "completed" : "in_progress",
    direction: "to_campus",
    departureAt: iso(0),
    canStartFrom: iso(-30),
    startedAt: now >= 1 ? stepAt(1) : null,
    completedAt: now === 3 ? stepAt(3) : null,
    plannedArrivalAt: iso(24),
    campusLabel: "University Centre",
    driver: { id: "d0d0d0d0-0000-4000-8000-000000000001", firstName: "Andrew", rating: 4.8, vehicle: { make: "Mazda", model: "3", colour: "Black", plate: "GDR418" } },
    passengers: [
      {
        requestId: RIDER_DEMO_REQUEST_ID,
        riderId: maya.id,
        firstName: maya.firstName,
        pickupLabel: PICKUP.label,
        pickupOrder: 2,
        plannedPickupAt: iso(12),
        status: now >= 2 ? "picked_up" : "waiting",
        markedAt: now >= 2 ? stepAt(2) : null,
      },
    ],
    passengerCount: 3,
    viewerRole: "rider",
  };
}

function riderRequest(): SeatRequest {
  const decided = new Date(startedAt - 24 * 60 * MINUTE).toISOString();
  return {
    id: RIDER_DEMO_REQUEST_ID,
    tripId: RIDER_DEMO_TRIP_ID,
    riderId: maya.id,
    status: "accepted",
    pickup: { ...PICKUP, walkSeconds: 240 },
    cost: { amountCents: 420, currency: "CAD", explanation: "9.3 km at $0.45/km" },
    autoAccepted: false,
    createdAt: decided,
    decidedAt: decided,
  };
}

/** From a little before the pickup to campus. Real routes follow the roads. */
const ROUTE: RouteFeature = {
  type: "Feature",
  geometry: {
    type: "LineString",
    coordinates: [
      [-97.1435, 49.8885],
      [PICKUP.lng, PICKUP.lat],
      [-97.1442, 49.8505],
      [-97.1405, 49.8250],
      [CAMPUS.lng, CAMPUS.lat],
    ],
  },
  properties: { tripId: RIDER_DEMO_TRIP_ID, distanceMeters: 9_300, durationSeconds: 24 * 60 },
};

/** What the rider demo trip's share link shows (#80), from the same trip day. Only asked
 * for while the trip is active: once it ends, the share mock answers 410. */
export function riderDemoSharedTrip(): SharedTrip {
  const day = riderDay();
  const pickup = riderRequest().pickup;
  return {
    status: day.status === "in_progress" ? "in_progress" : "scheduled",
    direction: day.direction,
    departureAt: day.departureAt,
    driverFirstName: day.driver.firstName,
    vehicle: day.driver.vehicle,
    riderFirstName: maya.firstName,
    pickupLabel: pickup.label,
    plannedPickupAt: day.passengers[0]?.plannedPickupAt ?? null,
    plannedArrivalAt: day.plannedArrivalAt,
    campusLabel: day.campusLabel,
  };
}

export const riderTripDayHandlers = [
  http.get(`*/api/trips/${RIDER_DEMO_TRIP_ID}/day`, async () => {
    await delay(150);
    return HttpResponse.json(riderDay());
  }),
  http.get(`*/api/trips/requests/${RIDER_DEMO_REQUEST_ID}`, () => HttpResponse.json(riderRequest())),
  http.get(`*/api/routing/trips/${RIDER_DEMO_TRIP_ID}/geometry`, () => HttpResponse.json(ROUTE)),
];
