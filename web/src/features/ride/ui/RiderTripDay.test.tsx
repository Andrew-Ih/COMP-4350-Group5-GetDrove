import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { TripDay, TripDayPassenger } from "@/features/drive";
import type { MapMarker, MapRoute } from "@/shared/map";
import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { SeatRequest } from "../model/tripDetail";
import { RiderTripDay } from "./RiderTripDay";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/ride/trip/t1/day",
}));

// The real map needs WebGL. This stand-in lists what it was asked to draw.
vi.mock("@/shared/map", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/shared/map")>();
  return {
    ...original,
    MapView: ({ markers = [] }: { routes?: MapRoute[]; markers?: MapMarker[] }) => (
      <ul aria-label="map">
        {markers.map((m) => (
          <li key={m.id}>
            {m.kind} {m.label}
          </li>
        ))}
      </ul>
    ),
  };
});

const TRIP_ID = "t1";
const maya = { id: "1", email: "maya@myumanitoba.ca", firstName: "Maya", lastName: "Singh", emailVerified: true, roles: ["user"] };
const minutes = (n: number) => new Date(Date.now() + n * 60_000).toISOString();

const mine = (changes: Partial<TripDayPassenger> = {}): TripDayPassenger => ({
  requestId: "q1",
  riderId: "1",
  firstName: "Maya",
  pickupLabel: "Osborne St & River Ave",
  pickupOrder: 1,
  plannedPickupAt: minutes(12),
  status: "waiting",
  markedAt: null,
  ...changes,
});

const day = (changes: Partial<TripDay> = {}): TripDay => ({
  tripId: TRIP_ID,
  status: "scheduled",
  direction: "to_campus",
  departureAt: minutes(10),
  canStartFrom: minutes(-20),
  startedAt: null,
  completedAt: null,
  plannedArrivalAt: minutes(34),
  campusLabel: "University Centre",
  driver: { id: "d1", firstName: "Andrew", rating: 4.8, vehicle: { make: "Mazda", model: "3", colour: "Black", plate: "GDR418" } },
  passengers: [mine()],
  passengerCount: 3,
  viewerRole: "rider",
  ...changes,
});

const request: SeatRequest = {
  id: "q1",
  tripId: TRIP_ID,
  riderId: "1",
  status: "accepted",
  pickup: { label: "Osborne St & River Ave", lat: 49.877, lng: -97.141, walkSeconds: 240 },
  cost: { amountCents: 420, currency: "CAD", explanation: "9.3 km at $0.45/km" },
  autoAccepted: false,
  createdAt: minutes(-600),
  decidedAt: minutes(-590),
};

type Answer = { status: number; body?: unknown };

function api(answer: Answer | (() => Answer)) {
  return mockApi({
    "/accounts/me": { status: 200, body: maya },
    [`/trips/${TRIP_ID}/day`]: typeof answer === "function" ? () => answer() : answer,
    "/trips/requests/q1": { status: 200, body: request },
    "/geometry": { status: 404, body: problem(404, "route_not_found", "no") },
  });
}

afterEach(() => vi.restoreAllMocks());

describe("RiderTripDay", () => {
  it("shows the plan before the trip starts: pickup, driver, car and plate", async () => {
    api({ status: 200, body: day() });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: /^Pickup at / })).toBeInTheDocument();
    expect(screen.getByText("Scheduled")).toBeInTheDocument();
    expect(screen.getByText(/Be at Osborne St & River Ave a few minutes early/)).toBeInTheDocument();
    expect(screen.getByText("Black Mazda 3")).toBeInTheDocument();
    expect(screen.getByLabelText("Plate GDR418")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Report or block Andrew" })).toBeInTheDocument();
    expect(screen.getByText("4.8")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Trip chat" })).toHaveAttribute("href", `/trips/${TRIP_ID}/chat`);
    expect(screen.getByRole("button", { name: "Share your trip" })).toBeInTheDocument();
    const trip = screen.getByRole("list", { name: "Your trip" });
    expect(trip).toHaveTextContent(/Pickup · .*Osborne St & River Ave.*Drop-off · .*University Centre/);
    expect(await screen.findByText("pickup Osborne St & River Ave")).toBeInTheDocument();
  });

  it("tells the rider to head out once the driver starts", async () => {
    api({ status: 200, body: day({ status: "in_progress", startedAt: minutes(-1) }) });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "Andrew is on the way" })).toBeInTheDocument();
    expect(screen.getByText("Under way")).toBeInTheDocument();
    expect(screen.getByText(/Head to Osborne St & River Ave now/)).toBeInTheDocument();
  });

  it("shows the arrival once picked up, with a tick on the map", async () => {
    api({ status: 200, body: day({ status: "in_progress", passengers: [mine({ status: "picked_up", markedAt: minutes(0) })] }) });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "On your way" })).toBeInTheDocument();
    expect(screen.getByText(/Arriving at University Centre around/)).toBeInTheDocument();
    expect(await screen.findByText("accepted Osborne St & River Ave")).toBeInTheDocument();
  });

  it("explains a no-show and its charge", async () => {
    api({ status: 200, body: day({ status: "in_progress", passengers: [mine({ status: "no_show", markedAt: minutes(0) })] }) });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "You were marked as a no-show" })).toBeInTheDocument();
    expect(screen.getByText(/No-shows are charged their full share/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Share your trip" })).not.toBeInTheDocument();
    expect(await screen.findByText("missed Osborne St & River Ave")).toBeInTheDocument();
  });

  it("says the trip is complete", async () => {
    api({ status: 200, body: day({ status: "completed", completedAt: minutes(0), passengers: [mine({ status: "picked_up" })] }) });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "Trip complete" })).toBeInTheDocument();
    expect(screen.getByText(/Your share will be charged to your card/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Share your trip" })).not.toBeInTheDocument();
  });

  it("sends the driver to their own page", async () => {
    const fetchSpy = api({ status: 200, body: day({ viewerRole: "driver" }) });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);
    await screen.findByRole("link", { name: "Open the driver's page" });
    // The driver's view lists every rider: none of their requests is looked up here.
    const asked = fetchSpy.mock.calls.map(([input]) => new URL(input instanceof Request ? input.url : String(input)).pathname);
    expect(asked.some((path) => path.includes("/trips/requests/"))).toBe(false);

    expect(await screen.findByRole("link", { name: "Open the driver's page" })).toHaveAttribute("href", "/drive/trips/t1/day");
  });

  it("follows the trip on its own while the page is open", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const steps = [
        day(),
        day({ status: "in_progress", startedAt: minutes(0) }),
        day({ status: "in_progress", startedAt: minutes(0), passengers: [mine({ status: "picked_up", markedAt: minutes(0) })] }),
      ];
      let polls = 0;
      api(() => ({ status: 200, body: steps[Math.min(polls++, steps.length - 1)] }));
      renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

      expect(await screen.findByRole("heading", { name: /^Pickup at / })).toBeInTheDocument();
      await vi.advanceTimersByTimeAsync(15_000);
      expect(await screen.findByRole("heading", { name: "Andrew is on the way" })).toBeInTheDocument();
      await vi.advanceTimersByTimeAsync(15_000);
      expect(await screen.findByRole("heading", { name: "On your way" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("tells someone without a seat that it isn't their trip", async () => {
    api({ status: 403, body: problem(403, "not_on_trip", "no") });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "You don't have a seat on this trip" })).toBeInTheDocument();
  });

  it("says when the driver cancelled the trip", async () => {
    api({ status: 409, body: problem(409, "trip_cancelled", "no") });
    renderWithProviders(<RiderTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "This trip was cancelled" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Find another ride" })).toHaveAttribute("href", "/ride");
  });
});
