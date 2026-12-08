import { tripsApi, unwrap } from "@/shared/api";

/** POST /api/trips/{tripId}/share: a link an accepted rider can send to someone outside the app. */
export function shareTrip(tripId: string) {
  return unwrap(tripsApi.POST("/{trip_id}/share", { params: { path: { trip_id: tripId } } }));
}

/** GET /api/trips/shared/{token}: what the link shows. No login needed. */
export function getSharedTrip(token: string) {
  return unwrap(tripsApi.GET("/shared/{token}", { params: { path: { token } } }));
}
