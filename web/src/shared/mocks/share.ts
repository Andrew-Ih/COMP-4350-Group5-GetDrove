import { delay, http, HttpResponse } from "msw";

import type { components as Trips } from "@/shared/api/generated/trips";

import { RIDER_DEMO_TRIP_ID, riderDemoCompleted, riderDemoSharedTrip } from "./riderTripDay";

/**
 * Mock API for sharing a trip with someone outside the app (#78): POST /api/trips/{id}/share
 * and GET /api/trips/shared/{token}, matching the Trips contract. Only the rider demo trip
 * can be shared (Maya has a seat on it). Its link follows that trip and stops working
 * (410) once it completes. The page needs no login, so it also opens in a private window:
 *   /ride/trip/77777777-7777-4777-8777-777777777777/day → Share your trip
 *   /shared/demo-share-rider-trip      the demo trip (until it completes)
 *   /shared/demo-share-ended           a link whose trip has ended (410)
 *   /shared/not-a-real-link            a link that doesn't exist (404)
 */

type ShareLink = Trips["schemas"]["ShareLink"];

export const DEMO_SHARE_TOKEN = "demo-share-rider-trip";
const ENDED_SHARE_TOKEN = "demo-share-ended";

function problem(status: number, code: string, detail: string, instance: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, detail, instance, code, requestId: "mock" },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

export const shareHandlers = [
  http.post("*/api/trips/:tripId/share", async ({ params, request }) => {
    await delay(300);
    const instance = `/${String(params.tripId)}/share`;
    if (params.tripId !== RIDER_DEMO_TRIP_ID) return problem(403, "not_accepted_rider", "Only riders accepted on this trip can share it", instance);
    if (riderDemoCompleted()) return problem(409, "trip_not_shareable", "The trip is completed or cancelled", instance);
    const trip = riderDemoSharedTrip();
    const arrival = new Date(trip.plannedArrivalAt ?? trip.departureAt).getTime();
    const link: ShareLink = {
      url: `${new URL(request.url).origin}/shared/${DEMO_SHARE_TOKEN}`,
      token: DEMO_SHARE_TOKEN,
      expiresAt: new Date(arrival + 2 * 3_600_000).toISOString(),
    };
    return HttpResponse.json(link, { status: 201 });
  }),

  http.get("*/api/trips/shared/:token", async ({ params }) => {
    await delay(150);
    const instance = `/shared/${String(params.token)}`;
    if (params.token === ENDED_SHARE_TOKEN || (params.token === DEMO_SHARE_TOKEN && riderDemoCompleted())) {
      return problem(410, "share_link_expired", "The trip has ended or the link expired", instance);
    }
    if (params.token !== DEMO_SHARE_TOKEN) return problem(404, "share_link_not_found", "Not a valid share link", instance);
    return HttpResponse.json(riderDemoSharedTrip());
  }),
];
