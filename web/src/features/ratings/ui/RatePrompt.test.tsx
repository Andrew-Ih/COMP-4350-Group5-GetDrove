import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { PendingRating } from "../model/ratings";
import { RatePrompt } from "./RatePrompt";

const andrew: PendingRating = {
  tripId: "t1",
  departureAt: "2026-12-01T13:50:00Z",
  direction: "to_campus",
  rateeId: "u1",
  rateeFirstName: "Andrew",
  rateeRole: "driver",
  closesAt: "2026-12-08T13:50:00Z",
};
const liam: PendingRating = { ...andrew, tripId: "t2", rateeId: "u2", rateeFirstName: "Liam", rateeRole: "rider" };

const RATED = { status: 201, body: { id: "r1", tripId: "t1", rateeId: "u1", stars: 4, comment: null, createdAt: "2026-12-01T15:00:00Z", visibleFrom: null } };

function api(items: PendingRating[], rated: { status: number; body: unknown } = RATED) {
  return mockApi({ "/ratings/pending": { status: 200, body: { items } }, "/ratings": rated });
}

const postedBodies = (fetchSpy: ReturnType<typeof api>) =>
  Promise.all(
    fetchSpy.mock.calls
      .map(([input]) => input as Request)
      .filter((request) => request.method === "POST")
      .map((request) => request.clone().json()),
  );

afterEach(() => vi.restoreAllMocks());

describe("RatePrompt", () => {
  it("lists who to rate, and rates one with stars and a comment", async () => {
    const user = userEvent.setup();
    const fetchSpy = api([andrew, liam]);
    renderWithProviders(<RatePrompt />);

    expect(await screen.findByRole("heading", { name: "Rate your trip" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rate Liam" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rate Andrew" }));

    const dialog = screen.getByRole("dialog", { name: "How was your ride with Andrew?" });
    const submit = within(dialog).getByRole("button", { name: "Submit rating" });
    expect(submit).toBeDisabled();

    await user.click(within(dialog).getByRole("radio", { name: "4 stars, Great" }));
    expect(within(dialog).getByRole("radio", { name: "4 stars, Great" })).toHaveAttribute("aria-checked", "true");
    await user.type(within(dialog).getByRole("textbox", { name: /Add a comment/ }), "  On time and friendly  ");
    await user.click(submit);

    expect(await within(dialog).findByText("Thanks for rating Andrew")).toBeInTheDocument();
    expect(await postedBodies(fetchSpy)).toEqual([{ tripId: "t1", rateeId: "u1", stars: 4, comment: "On time and friendly" }]);

    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("sends no comment when it's left empty, and closes with Escape", async () => {
    const user = userEvent.setup();
    const fetchSpy = api([andrew]);
    renderWithProviders(<RatePrompt />);

    await user.click(await screen.findByRole("button", { name: "Rate Andrew" }));
    await user.click(screen.getByRole("radio", { name: "5 stars, Excellent" }));
    await user.click(screen.getByRole("button", { name: "Submit rating" }));
    expect(await screen.findByText("Thanks for rating Andrew")).toBeInTheDocument();
    expect((await postedBodies(fetchSpy))[0]).toMatchObject({ stars: 5, comment: null });

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps keyboard focus in the dialog, and gives it back to the Rate button on close", async () => {
    const user = userEvent.setup();
    api([andrew, liam]);
    renderWithProviders(<RatePrompt />);

    const rateAndrew = await screen.findByRole("button", { name: "Rate Andrew" });
    rateAndrew.focus();
    await user.keyboard("{Enter}");

    const dialog = screen.getByRole("dialog", { name: "How was your ride with Andrew?" });
    expect(dialog).toHaveFocus();
    // Round the dialog's controls both ways, never out to the page behind it.
    for (let i = 0; i < 10; i++) {
      await user.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
    for (let i = 0; i < 10; i++) {
      await user.tab({ shift: true });
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(rateAndrew).toHaveFocus();
  });

  it("after a rating, gives focus to the card's heading, as that person leaves the list", async () => {
    const user = userEvent.setup();
    api([andrew, liam]);
    renderWithProviders(<RatePrompt />);

    await user.click(await screen.findByRole("button", { name: "Rate Andrew" }));
    await user.click(screen.getByRole("radio", { name: "4 stars, Great" }));
    await user.click(screen.getByRole("button", { name: "Submit rating" }));
    await user.click(await screen.findByRole("button", { name: "Done" }));

    expect(screen.getByRole("heading", { name: "Rate your trip" })).toHaveFocus();
  });

  it("moves focus to Done when the thank-you replaces the form", async () => {
    const user = userEvent.setup();
    api([andrew]);
    renderWithProviders(<RatePrompt />);

    await user.click(await screen.findByRole("button", { name: "Rate Andrew" }));
    await user.click(screen.getByRole("radio", { name: "5 stars, Excellent" }));
    await user.click(screen.getByRole("button", { name: "Submit rating" }));

    expect(await screen.findByRole("button", { name: "Done" })).toHaveFocus();
  });

  it("only shows one trip's people on that trip's page", async () => {
    api([andrew, liam]);
    renderWithProviders(<RatePrompt tripId="t2" />);

    expect(await screen.findByRole("button", { name: "Rate Liam" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Rate Andrew" })).not.toBeInTheDocument();
  });

  it("explains when they've already been rated", async () => {
    const user = userEvent.setup();
    api([andrew], { status: 409, body: problem(409, "already_rated", "Already rated") });
    renderWithProviders(<RatePrompt />);

    await user.click(await screen.findByRole("button", { name: "Rate Andrew" }));
    await user.click(screen.getByRole("radio", { name: "3 stars, Okay" }));
    await user.click(screen.getByRole("button", { name: "Submit rating" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("You've already rated Andrew for this trip.");
  });

  it("shows nothing when there's no one to rate, or the list can't be loaded", async () => {
    const empty = api([]);
    const { unmount } = renderWithProviders(<RatePrompt />);
    await vi.waitFor(() => expect(empty).toHaveBeenCalled());
    expect(screen.queryByRole("heading", { name: "Rate your trip" })).not.toBeInTheDocument();
    unmount();
    vi.restoreAllMocks();

    const failing = mockApi({ "/ratings/pending": { status: 501, body: problem(501, "not_implemented", "Not implemented yet") } });
    renderWithProviders(<RatePrompt />);
    await vi.waitFor(() => expect(failing).toHaveBeenCalled());
    expect(screen.queryByRole("heading", { name: "Rate your trip" })).not.toBeInTheDocument();
  });
});
