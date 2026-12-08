import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { LngLat } from "@/shared/map";
import { mockFetch, OFFLINE, problem } from "@/shared/testing/render";

import { useWalkLine } from "./useWalkLine";

const YOU: LngLat = [-97.1438, 49.8768];
const PICKUP = { lat: 49.877, lng: -97.141 };
const STRAIGHT: LngLat[] = [YOU, [PICKUP.lng, PICKUP.lat]];
const STREETS: LngLat[] = [YOU, [-97.1438, 49.877], [PICKUP.lng, PICKUP.lat]];

function render(you: LngLat | undefined, pickup: typeof PICKUP | undefined) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  return renderHook(() => useWalkLine(you, pickup), { wrapper });
}

afterEach(() => vi.restoreAllMocks());

describe("useWalkLine", () => {
  it("draws a straight line at first, then the walk along the streets", async () => {
    const fetchSpy = mockFetch({
      status: 200,
      body: { geometry: { type: "LineString", coordinates: STREETS }, distanceMeters: 320, durationSeconds: 240 },
    });

    const { result } = render(YOU, PICKUP);

    expect(result.current).toEqual(STRAIGHT);
    await waitFor(() => expect(result.current).toEqual(STREETS));

    // The rider's location goes in the body, never the URL.
    const request = fetchSpy.mock.calls[0]![0] as Request;
    expect(request.method).toBe("POST");
    expect(new URL(request.url).pathname).toMatch(/\/routing\/walk$/);
    expect(new URL(request.url).search).toBe("");
    expect(await request.json()).toEqual({ origin: { lat: YOU[1], lng: YOU[0] }, destination: PICKUP });
  });

  it.each([
    ["Routing is down", { status: 503, body: problem(503, "routing_unavailable", "Try again") }],
    ["there's no walking route", { status: 422, body: problem(422, "invalid_input", "No walking route") }],
    ["the rider is offline", OFFLINE],
  ])("keeps the straight line when %s", async (_, response) => {
    const fetchSpy = mockFetch(response);

    const { result } = render(YOU, PICKUP);

    await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(result.current).toEqual(STRAIGHT);
  });

  it("draws nothing and asks for nothing without a location or a pickup", () => {
    const fetchSpy = mockFetch();

    expect(render(undefined, PICKUP).result.current).toBeUndefined();
    expect(render(YOU, undefined).result.current).toBeUndefined();
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
