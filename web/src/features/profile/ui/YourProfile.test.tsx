import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { PublicProfile } from "../model/profile";
import { YourProfile } from "./YourProfile";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/account/profile",
}));

const me = { id: "1", email: "maya@myumanitoba.ca", firstName: "Maya", lastName: "Singh", emailVerified: true, roles: ["user"] };
const profile: PublicProfile = {
  id: "1",
  firstName: "Maya",
  rating: 4.7,
  ratingCount: 9,
  tripCount: 14,
  isDriver: true,
  vehicle: { make: "Toyota", model: "Corolla", colour: "Blue" },
  noShowCount: 1,
  lateCancellationCount: 0,
};

const api = (answer: { status: number; body: unknown }) => mockApi({ "/accounts/me": { status: 200, body: me }, "/users/1/profile": answer });

afterEach(() => vi.restoreAllMocks());

describe("YourProfile", () => {
  it("shows the rating, trips, no-shows and, for a driver, late cancellations and the car", async () => {
    api({ status: 200, body: profile });
    renderWithProviders(<YourProfile />);

    expect(await screen.findByText("4.7 from 9 ratings")).toBeInTheDocument();
    expect(screen.getByText("14")).toBeInTheDocument();
    expect(screen.getByText("1 no-show")).toBeInTheDocument();
    expect(screen.getByText(/repeat no-shows can stop them being auto-accepted/)).toBeInTheDocument();
    expect(screen.getByText("0 late cancellations")).toBeInTheDocument();
    expect(screen.getByText("Blue Toyota Corolla")).toBeInTheDocument();
    expect(screen.getByText(/never see your email/)).toBeInTheDocument();
  });

  it("leaves out the driver's parts for a rider", async () => {
    api({ status: 200, body: { ...profile, isDriver: false, vehicle: null, rating: null, ratingCount: 0, noShowCount: 0 } });
    renderWithProviders(<YourProfile />);

    expect(await screen.findByText("No ratings yet")).toBeInTheDocument();
    expect(screen.getByText("0 no-shows")).toBeInTheDocument();
    expect(screen.queryByText("Late cancellations")).not.toBeInTheDocument();
    expect(screen.queryByText("Your car")).not.toBeInTheDocument();
  });

  it("offers to try again when the profile can't load", async () => {
    api({ status: 503, body: problem(503, "service_unavailable", "Try again later") });
    renderWithProviders(<YourProfile />);

    expect(await screen.findByText("We couldn't load your profile.", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
