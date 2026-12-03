import { notificationsApi, routingApi, unwrap } from "@/shared/api";

import { CHAT_PAGE_SIZE } from "../model/chat";

/** GET /api/notifications/trips/{id}/messages: the members and messages after `after`. */
export function getMessages(tripId: string, after?: number) {
  return unwrap(
    notificationsApi.GET("/trips/{trip_id}/messages", {
      params: { path: { trip_id: tripId }, query: { limit: CHAT_PAGE_SIZE, ...(after !== undefined && { after }) } },
    }),
  );
}

/** POST /api/notifications/trips/{id}/messages as the logged-in user. */
export function sendMessage(tripId: string, body: string) {
  return unwrap(notificationsApi.POST("/trips/{trip_id}/messages", { params: { path: { trip_id: tripId } }, body: { body } }));
}

/** The trip's route, for the map beside the chat. */
export function getRoute(tripId: string) {
  return unwrap(routingApi.GET("/trips/{trip_id}/geometry", { params: { path: { trip_id: tripId } } }));
}
