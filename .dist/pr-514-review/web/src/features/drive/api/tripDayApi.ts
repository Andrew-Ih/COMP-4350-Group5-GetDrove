import { tripsApi, unwrap } from "@/shared/api";

import type { PassengerAction } from "../model/tripDay";

const trip = (tripId: string) => ({ params: { path: { trip_id: tripId } } });

/** GET /api/trips/{id}/day: the trip on its day, riders in pickup order (#156). */
export function getTripDay(tripId: string) {
  return unwrap(tripsApi.GET("/{trip_id}/day", trip(tripId)));
}

/** POST /api/trips/{id}/start: from 30 minutes before departure. Returns the updated day. */
export function startTrip(tripId: string) {
  return unwrap(tripsApi.POST("/{trip_id}/start", trip(tripId)));
}

/** POST /api/trips/{id}/passengers/{requestId}/picked-up or /no-show. Returns the updated day. */
export function markPassenger(tripId: string, requestId: string, action: PassengerAction) {
  const params = { params: { path: { trip_id: tripId, request_id: requestId } } };
  return action === "picked_up"
    ? unwrap(tripsApi.POST("/{trip_id}/passengers/{request_id}/picked-up", params))
    : unwrap(tripsApi.POST("/{trip_id}/passengers/{request_id}/no-show", params));
}

/** POST /api/trips/{id}/complete: once every rider is marked. Returns the updated day. */
export function completeTrip(tripId: string) {
  return unwrap(tripsApi.POST("/{trip_id}/complete", trip(tripId)));
}
