// @vitest-environment node

import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";

import { DEMO_TRIP_ID } from "./requests";
import { server } from "./server";
import { resetTripDay } from "./tripDay";

const base = `http://localhost/api/trips/${DEMO_TRIP_ID}`;
const LIAM = "a1a1a1a1-0000-4000-8000-000000000004";
const NOOR = "a1a1a1a1-0000-4000-8000-000000000005";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => resetTripDay());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const post = (path: string) => fetch(`${base}${path}`, { method: "POST" });

describe("trip day mock", () => {
  it("goes through the whole day in order", async () => {
    expect((await (await fetch(`${base}/day`)).json()).status).toBe("scheduled");
    expect((await (await post("/start")).json()).status).toBe("in_progress");
    await post(`/passengers/${LIAM}/picked-up`);
    const marked = await (await post(`/passengers/${NOOR}/no-show`)).json();
    expect(marked.passengers.map((p: { status: string }) => p.status)).toEqual(["picked_up", "no_show"]);
    expect((await (await post("/complete")).json()).status).toBe("completed");
  });

  it("refuses actions out of order with the contract's codes", async () => {
    expect((await (await post(`/passengers/${LIAM}/picked-up`)).json()).code).toBe("trip_not_in_progress");
    await post("/start");
    expect((await (await post("/start")).json()).code).toBe("trip_not_startable");
    expect((await (await post("/complete")).json()).code).toBe("passengers_not_marked");
    await post(`/passengers/${LIAM}/picked-up`);
    expect((await (await post(`/passengers/${LIAM}/no-show`)).json()).code).toBe("passenger_already_marked");
  });

  it("doesn't know other trips", async () => {
    const response = await fetch("http://localhost/api/trips/someone-else/day");
    expect(response.status).toBe(404);
  });
});
