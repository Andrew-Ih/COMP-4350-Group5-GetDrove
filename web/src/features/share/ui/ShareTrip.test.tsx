import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import { ShareTrip } from "./ShareTrip";

const LINK = { url: "https://getdrove.duckdns.org/shared/abc123xyz789", token: "abc123xyz789", expiresAt: "2026-12-07T16:14:00Z" };

afterEach(() => vi.restoreAllMocks());

describe("ShareTrip", () => {
  it("makes a link and copies it", async () => {
    const user = userEvent.setup();
    const fetchSpy = mockApi({ "/trips/t1/share": { status: 201, body: LINK } });
    renderWithProviders(<ShareTrip tripId="t1" />);

    expect(screen.getByText(/They see your driver, the car and your pickup, not your address/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Share your trip" }));

    expect(await screen.findByRole("textbox", { name: "Link to your trip" })).toHaveValue(LINK.url);
    expect(fetchSpy.mock.calls.map(([input]) => (input as Request).method)).toEqual(["POST"]);

    await user.click(screen.getByRole("button", { name: "Copy link" }));
    expect(screen.getByRole("status")).toHaveTextContent("Link copied");
    expect(await navigator.clipboard.readText()).toBe(LINK.url);
  });

  it("explains when the trip has already ended", async () => {
    const user = userEvent.setup();
    mockApi({ "/trips/t1/share": { status: 409, body: problem(409, "trip_not_shareable", "The trip is completed or cancelled") } });
    renderWithProviders(<ShareTrip tripId="t1" />);

    await user.click(screen.getByRole("button", { name: "Share your trip" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This trip has ended, so it can't be shared.");
  });

  it("asks to try again when the link can't be made", async () => {
    const user = userEvent.setup();
    mockApi({ "/trips/t1/share": { status: 500, body: problem(500, "unexpected_error", "Something went wrong") } });
    renderWithProviders(<ShareTrip tripId="t1" />);

    await user.click(screen.getByRole("button", { name: "Share your trip" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't make a link. Try again.");
    expect(screen.getByRole("button", { name: "Share your trip" })).toBeEnabled();
  });
});
