import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { SharedTrip } from "../model/share";
import { SharedTripPage } from "./SharedTripPage";

const minutes = (n: number) => new Date(Date.now() + n * 60_000).toISOString();

const TRIP: SharedTrip = {
  status: "in_progress",
  direction: "to_campus",
  departureAt: minutes(-5),
  driverFirstName: "Andrew",
  vehicle: { make: "Mazda", model: "3", colour: "Black", plate: "GDR418" },
  riderFirstName: "Maya",
  pickupLabel: "Osborne St & River Ave",
  plannedPickupAt: minutes(5),
  plannedArrivalAt: minutes(20),
  campusLabel: "University Centre",
};

afterEach(() => vi.restoreAllMocks());

describe("SharedTripPage", () => {
  it("shows only the trip: driver, car, pickup, times and status, with no login", async () => {
    const fetchSpy = mockApi({ "/trips/shared/abc123xyz789": { status: 200, body: TRIP } });
    renderWithProviders(<SharedTripPage token="abc123xyz789" />);

    expect(await screen.findByRole("heading", { name: "Maya's ride to campus is under way" })).toBeInTheDocument();
    expect(screen.getByText("Under way")).toBeInTheDocument();
    expect(screen.getByText("Andrew")).toBeInTheDocument();
    expect(screen.getByText(/Black Mazda 3/)).toHaveTextContent("plate GDR418");
    const ride = screen.getByRole("list", { name: "The ride" });
    expect(ride).toHaveTextContent(/Pickup.*Osborne St & River Ave.*Around .*Arrives at.*University Centre/);
    const sent = fetchSpy.mock.calls.map(([input]) => (input as Request).headers.has("Authorization"));
    expect(sent).toEqual([false]);
  });

  it("says the trip has ended once the link stops working", async () => {
    mockApi({ "/trips/shared/abc123xyz789": { status: 410, body: problem(410, "share_link_expired", "The trip has ended or the link expired") } });
    renderWithProviders(<SharedTripPage token="abc123xyz789" />);

    expect(await screen.findByRole("heading", { name: "This trip has ended" })).toBeInTheDocument();
    expect(screen.queryByText("Andrew")).not.toBeInTheDocument();
  });

  it("says a link that doesn't exist doesn't work", async () => {
    mockApi({ "/trips/shared/nope-nope-nope": { status: 404, body: problem(404, "share_link_not_found", "Not a valid share link") } });
    renderWithProviders(<SharedTripPage token="nope-nope-nope" />);

    expect(await screen.findByRole("heading", { name: "This link doesn't work" })).toBeInTheDocument();
  });

  it("offers to try again when the service fails", async () => {
    mockApi({ "/trips/shared/abc123xyz789": { status: 503, body: problem(503, "service_unavailable", "Try again later") } });
    renderWithProviders(<SharedTripPage token="abc123xyz789" />);

    expect(await screen.findByRole("heading", { name: "We couldn't load this trip" }, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
