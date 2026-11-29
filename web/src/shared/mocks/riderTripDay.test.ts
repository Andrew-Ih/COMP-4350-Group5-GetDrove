// @vitest-environment node

import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { RIDER_DEMO_REQUEST_ID, RIDER_DEMO_STEP_MS, RIDER_DEMO_TRIP_ID, resetRiderTripDay } from "./riderTripDay";
import { server } from "./server";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const dayAfter = async (steps: number) => {
  resetRiderTripDay(Date.now() - steps * RIDER_DEMO_STEP_MS - 1);
  return (await fetch(`http://localhost/api/trips/${RIDER_DEMO_TRIP_ID}/day`)).json();
};

describe("rider trip day mock", () => {
  it("plays the day out for the rider", async () => {
    expect((await dayAfter(0)).status).toBe("scheduled");
    expect((await dayAfter(1)).status).toBe("in_progress");
    const pickedUp = await dayAfter(2);
    expect(pickedUp.passengers[0].status).toBe("picked_up");
    expect(pickedUp.viewerRole).toBe("rider");
    expect((await dayAfter(3)).status).toBe("completed");
  });

  it("answers the rider's request and the route for the map", async () => {
    const request = await (await fetch(`http://localhost/api/trips/requests/${RIDER_DEMO_REQUEST_ID}`)).json();
    expect(request.status).toBe("accepted");
    const route = await (await fetch(`http://localhost/api/routing/trips/${RIDER_DEMO_TRIP_ID}/geometry`)).json();
    expect(route.geometry.coordinates.length).toBeGreaterThan(1);
  });
});
