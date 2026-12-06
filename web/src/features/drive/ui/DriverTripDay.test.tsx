import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MapMarker, MapRoute } from "@/shared/map";
import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { TripDay, TripDayPassenger } from "../model/tripDay";
import { DriverTripDay } from "./DriverTripDay";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/drive/trips/t1/day",
}));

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

const passenger = (name: string, status: TripDayPassenger["status"] = "waiting", order = 1): TripDayPassenger => ({
  requestId: `q-${name}`,
  riderId: `r-${name}`,
  firstName: name,
  pickupLabel: `${name}'s corner`,
  pickupOrder: order,
  plannedPickupAt: minutes(10 + order),
  status,
  markedAt: status === "waiting" ? null : minutes(0),
});

const day = (changes: Partial<TripDay> = {}): TripDay => ({
  tripId: TRIP_ID,
  status: "scheduled",
  direction: "to_campus",
  departureAt: minutes(20),
  canStartFrom: minutes(-10),
  startedAt: null,
  completedAt: null,
  plannedArrivalAt: minutes(45),
  campusLabel: "University Centre",
  driver: { id: "1", firstName: "Maya", rating: 4.8, vehicle: null },
  passengers: [passenger("Liam", "waiting", 1), passenger("Noor", "waiting", 2)],
  passengerCount: 2,
  viewerRole: "driver",
  ...changes,
});

type Answer = { status: number; body?: unknown };

function api(routes: { day?: Answer; start?: Answer; pickedUp?: Answer; noShow?: Answer; complete?: Answer } = {}) {
  return mockApi({
    "/accounts/me": { status: 200, body: maya },
    [`/trips/${TRIP_ID}/day`]: routes.day ?? { status: 200, body: day() },
    [`/trips/${TRIP_ID}/start`]: routes.start ?? { status: 200, body: day({ status: "in_progress" }) },
    "/picked-up": routes.pickedUp ?? { status: 500, body: problem(500, "unexpected_error", "no") },
    "/no-show": routes.noShow ?? { status: 500, body: problem(500, "unexpected_error", "no") },
    [`/trips/${TRIP_ID}/complete`]: routes.complete ?? { status: 500, body: problem(500, "unexpected_error", "no") },
    [`/trips/${TRIP_ID}/requests`]: { status: 200, body: [] },
    "/geometry": { status: 404, body: problem(404, "trip_not_found", "no") },
  });
}

const row = (name: string) => screen.getByRole("listitem", { name: `Rider ${name}` });

afterEach(() => vi.restoreAllMocks());

describe("DriverTripDay", () => {
  it("lists the riders in pickup order and starts the trip", async () => {
    const fetchSpy = api();
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    expect(await screen.findByText("Not started")).toBeInTheDocument();
    expect(within(row("Liam")).getByText(/Liam's corner/)).toBeInTheDocument();
    expect(screen.getAllByRole("listitem", { name: /^Rider / }).map((li) => li.getAttribute("aria-label"))).toEqual(["Rider Liam", "Rider Noor"]);
    expect(screen.getByRole("link", { name: "Trip chat" })).toHaveAttribute("href", `/trips/${TRIP_ID}/chat`);

    await userEvent.click(screen.getByRole("button", { name: /Start trip/ }));

    expect(await screen.findByText("Under way")).toBeInTheDocument();
    expect(fetchSpy.mock.calls.some(([input]) => String(input instanceof Request ? input.url : input).endsWith("/start"))).toBe(true);
  });

  it("can't be started until 30 minutes before departure", async () => {
    api({ day: { status: 200, body: day({ canStartFrom: minutes(60) }) } });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("button", { name: /Start trip/ })).toBeDisabled();
    expect(screen.getByText(/^You can start from/)).toBeInTheDocument();
  });

  it("marks a rider picked up", async () => {
    const started = day({ status: "in_progress" });
    api({
      day: { status: 200, body: started },
      pickedUp: { status: 200, body: { ...started, passengers: [passenger("Liam", "picked_up", 1), passenger("Noor", "waiting", 2)] } },
    });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    await userEvent.click(await screen.findByRole("button", { name: "Picked up Liam" }));

    await waitFor(() => expect(within(row("Liam")).getByText(/^Picked up/)).toBeInTheDocument());
    // The marking buttons go; Report or block stays.
    expect(within(row("Liam")).queryByRole("button", { name: "Picked up Liam" })).not.toBeInTheDocument();
    expect(within(row("Liam")).queryByRole("button", { name: "Liam didn't come" })).not.toBeInTheDocument();
  });

  it("asks before marking a no-show", async () => {
    const started = day({ status: "in_progress" });
    const fetchSpy = api({
      day: { status: 200, body: started },
      noShow: { status: 200, body: { ...started, passengers: [passenger("Liam", "waiting", 1), passenger("Noor", "no_show", 2)] } },
    });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    await userEvent.click(await screen.findByRole("button", { name: "Noor didn't come" }));
    expect(within(row("Noor")).getByText(/Mark Noor as a no-show\?/)).toBeInTheDocument();
    expect(fetchSpy.mock.calls.some(([input]) => String(input instanceof Request ? input.url : input).endsWith("/no-show"))).toBe(false);

    await userEvent.click(within(row("Noor")).getByRole("button", { name: "Yes, no-show" }));

    await waitFor(() => expect(within(row("Noor")).getByText("No-show")).toBeInTheDocument());
  });

  it("completes the trip only once every rider is marked", async () => {
    const waiting = day({ status: "in_progress", passengers: [passenger("Liam", "picked_up", 1), passenger("Noor", "waiting", 2)] });
    api({ day: { status: 200, body: waiting } });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    expect(await screen.findByRole("button", { name: /Complete trip/ })).toBeDisabled();
    expect(screen.getByText(/Mark the last rider first/)).toBeInTheDocument();
  });

  it("asks before completing, since it charges the riders", async () => {
    const user = userEvent.setup();
    const marked = day({ status: "in_progress", passengers: [passenger("Liam", "picked_up", 1), passenger("Noor", "no_show", 2)] });
    const fetchSpy = api({ day: { status: 200, body: marked }, complete: { status: 200, body: { ...marked, status: "completed" } } });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);
    const completeCalls = () => fetchSpy.mock.calls.filter(([input]) => String(input instanceof Request ? input.url : input).endsWith("/complete"));

    await user.click(await screen.findByRole("button", { name: /Complete trip/ }));
    const confirm = screen.getByRole("group", { name: "Complete the trip?" });
    expect(within(confirm).getByText(/charged their share, and no-shows their full share/)).toBeInTheDocument();
    expect(completeCalls()).toHaveLength(0);

    await user.click(within(confirm).getByRole("button", { name: "Not yet" }));
    expect(screen.queryByRole("group", { name: "Complete the trip?" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Complete trip/ }));
    await user.click(within(screen.getByRole("group", { name: "Complete the trip?" })).getByRole("button", { name: "Yes, complete" }));
    expect(await screen.findByText(/^Trip complete/)).toBeInTheDocument();
    expect(completeCalls()).toHaveLength(1);
  });

  it("shows the finished trip", async () => {
    const marked = day({ status: "in_progress", passengers: [passenger("Liam", "picked_up", 1), passenger("Noor", "no_show", 2)] });
    api({
      day: { status: 200, body: marked },
      complete: { status: 200, body: { ...marked, status: "completed", completedAt: minutes(0) } },
    });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    await userEvent.click(await screen.findByRole("button", { name: /Complete trip/ }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, complete" }));

    expect(await screen.findByText(/1 picked up · 1 no-show/)).toBeInTheDocument();
    expect(screen.getByText("Completed")).toBeInTheDocument();
  });

  it("explains a refused action and refreshes the list", async () => {
    const started = day({ status: "in_progress" });
    api({
      day: { status: 200, body: started },
      pickedUp: { status: 409, body: problem(409, "passenger_already_marked", "The rider was already marked") },
    });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    await userEvent.click(await screen.findByRole("button", { name: "Picked up Liam" }));

    expect(await screen.findByText(/That rider was already marked/)).toBeInTheDocument();
  });

  it("tells a rider this page is the driver's", async () => {
    api({ day: { status: 200, body: day({ viewerRole: "rider", passengers: [passenger("Liam")] }) } });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    expect(await screen.findByText("This is the driver's page")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Start trip/ })).not.toBeInTheDocument();
  });

  it("says when the trip was cancelled", async () => {
    api({ day: { status: 409, body: problem(409, "trip_cancelled", "The trip was cancelled") } });
    renderWithProviders(<DriverTripDay tripId={TRIP_ID} />);

    expect(await screen.findByText("This trip was cancelled")).toBeInTheDocument();
  });
});
