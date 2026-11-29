import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { Earnings, EarningsTrip } from "../model/earnings";
import { EarningsPage } from "./EarningsPage";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/drive/earnings",
}));

const maya = { id: "1", email: "maya@myumanitoba.ca", firstName: "Maya", lastName: "Singh", emailVerified: true, roles: ["user"] };

const earnings = (changes: Partial<Earnings> = {}): Earnings => ({
  period: { kind: "term", label: "Fall term 2026", startsOn: "2026-09-02", endsOn: "2026-12-18" },
  currency: "CAD",
  totalCents: 28640,
  pendingCents: 1860,
  settledCents: 26780,
  tripCount: 24,
  seatCount: 61,
  pendingTripCount: 2,
  nextPayoutOn: "2026-10-09",
  weeks: [
    { weekStart: "2026-08-31", amountCents: 3820 },
    { weekStart: "2026-09-07", amountCents: 6140 },
    { weekStart: "2026-09-14", amountCents: 7280 },
  ],
  ...changes,
});

const trip = (n: number, changes: Partial<EarningsTrip> = {}): EarningsTrip => ({
  tripId: `t${n}`,
  departureAt: new Date(2026, 9, 3 - n, 7, 35).toISOString(),
  direction: "to_campus",
  riderCount: 3,
  amountCents: 1140,
  status: "settled",
  settlesOn: null,
  ...changes,
});

type Answer = { status: number; body?: unknown };

function api(totals: (url: URL) => Answer, trips: (url: URL) => Answer = () => ({ status: 200, body: { items: [trip(1, { status: "pending", settlesOn: "2026-10-09" }), trip(2)], nextCursor: null } })) {
  return mockApi({
    "/accounts/me": { status: 200, body: maya },
    "/earnings/trips": trips,
    "/earnings": totals,
  });
}

afterEach(() => vi.restoreAllMocks());

describe("EarningsPage", () => {
  it("shows the term's total, pending and settled amounts", async () => {
    api(() => ({ status: 200, body: earnings() }));
    renderWithProviders(<EarningsPage />);

    expect(await screen.findByText("$286.40")).toBeInTheDocument();
    expect(screen.getByText("Fall term 2026 · Sep 2 – Dec 18")).toBeInTheDocument();
    expect(screen.getByText("Total earned this term")).toBeInTheDocument();
    expect(screen.getByText("24 trips · 61 rider seats shared")).toBeInTheDocument();
    expect(screen.getByText("$18.60")).toBeInTheDocument();
    expect(screen.getByText("2 trips · pays out Fri, Oct 9")).toBeInTheDocument();
    expect(screen.getByText("$267.80")).toBeInTheDocument();
  });

  it("charts the weeks with their amounts", async () => {
    api(() => ({ status: 200, body: earnings() }));
    renderWithProviders(<EarningsPage />);

    const chart = await screen.findByRole("list", { name: "Earnings per week" });
    expect(within(chart).getAllByRole("listitem")).toHaveLength(3);
    expect(within(chart).getByText("Sep 7: $61.40")).toBeInTheDocument();
    expect(screen.getByText("Best week: $72.80")).toBeInTheDocument();
  });

  it("lists the completed trips with their status", async () => {
    api(() => ({ status: 200, body: earnings() }));
    renderWithProviders(<EarningsPage />);

    const rows = await screen.findAllByRole("row");
    expect(rows).toHaveLength(3); // the header and two trips
    expect(within(rows[1]!).getByText("Pending")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Settled")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("$11.40")).toBeInTheDocument();
  });

  it("pages through the trips with arrows, numbering them from 1", async () => {
    const user = userEvent.setup();
    const cursors: (string | null)[] = [];
    api(
      () => ({ status: 200, body: earnings({ tripCount: 4 }) }),
      (url) => {
        cursors.push(url.searchParams.get("cursor"));
        return {
          status: 200,
          body: url.searchParams.get("cursor") ? { items: [trip(3), trip(4)], nextCursor: null } : { items: [trip(1), trip(2)], nextCursor: "2" },
        };
      },
    );
    renderWithProviders(<EarningsPage />);

    expect(await screen.findByText("1–2 of 4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous trips" })).toBeDisabled();
    let rows = screen.getAllByRole("row");
    expect((rows[1] as HTMLTableRowElement).cells[0]).toHaveTextContent(/^1$/); // the # column

    await user.click(screen.getByRole("button", { name: "Next trips" }));
    expect(await screen.findByText("3–4 of 4")).toBeInTheDocument();
    rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(3); // the header and this page's two trips
    expect((rows[1] as HTMLTableRowElement).cells[0]).toHaveTextContent(/^3$/);
    expect((rows[2] as HTMLTableRowElement).cells[0]).toHaveTextContent(/^4$/);
    expect(screen.getByRole("button", { name: "Next trips" })).toBeDisabled();

    // Going back shows the first page again without asking for it.
    await user.click(screen.getByRole("button", { name: "Previous trips" }));
    expect(await screen.findByText("1–2 of 4")).toBeInTheDocument();
    expect(cursors).toEqual([null, "2"]);
  });

  it("switches to all time", async () => {
    const user = userEvent.setup();
    const asked: string[] = [];
    api((url) => {
      const period = url.searchParams.get("period") ?? "";
      asked.push(period);
      return {
        status: 200,
        body: period === "all" ? earnings({ period: { kind: "all", label: "All time", startsOn: null, endsOn: null }, totalCents: 31240 }) : earnings(),
      };
    });
    renderWithProviders(<EarningsPage />);

    await screen.findByText("$286.40");
    await user.click(screen.getByRole("radio", { name: "All time" }));
    expect(await screen.findByText("$312.40")).toBeInTheDocument();
    expect(screen.getByText("Total earned")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "All time" })).toHaveAttribute("aria-checked", "true");
    expect(asked).toContain("all");
  });

  it("shows an empty state for a driver with no completed trips", async () => {
    api(() => ({
      status: 200,
      body: earnings({ totalCents: 0, pendingCents: 0, settledCents: 0, tripCount: 0, seatCount: 0, pendingTripCount: 0, nextPayoutOn: null, weeks: [] }),
    }));
    renderWithProviders(<EarningsPage />);

    expect(await screen.findByRole("heading", { name: "No earnings this term yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Post a trip" })).toHaveAttribute("href", "/drive/new");
  });

  it("offers to try again when the earnings can't load", async () => {
    api(() => ({ status: 503, body: problem(503, "service_unavailable", "Payments is down") }));
    renderWithProviders(<EarningsPage />);

    expect(await screen.findByRole("heading", { name: "We couldn't load your earnings" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
