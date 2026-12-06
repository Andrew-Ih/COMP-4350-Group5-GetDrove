import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockFetch, OFFLINE, problem, renderWithProviders } from "@/shared/testing/render";

import { NOT_FOUND_MESSAGE, TOO_SHORT_MESSAGE } from "../model/places";
import { AddressSearch } from "./AddressSearch";

const osborne = { label: "750 Osborne Street, Fort Rouge", lat: 49.8664, lng: -97.1386 };
const forks = { label: "The Forks, Downtown", lat: 49.8875, lng: -97.1306 };

afterEach(() => vi.restoreAllMocks());

function renderSearch(onPick = vi.fn(), chosen?: string, onLocate = vi.fn()) {
  return renderWithProviders(<AddressSearch label="Pickup area" chosen={chosen} locating={false} onLocate={onLocate} onPick={onPick} />);
}

async function search(text: string) {
  await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), text);
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
}

describe("AddressSearch", () => {
  it("looks up what was typed only when Search is pressed, then picks a match like a tap", async () => {
    const fetchSpy = mockFetch({ status: 200, body: { places: [osborne, forks] } });
    const onPick = vi.fn();
    renderSearch(onPick);

    await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), " 750 Osborne St ");
    expect(fetchSpy).not.toHaveBeenCalled(); // nothing while typing
    await userEvent.click(screen.getByRole("button", { name: "Search" }));

    const request = fetchSpy.mock.calls[0]![0] as Request;
    expect(request.method).toBe("POST");
    expect(new URL(request.url).pathname).toBe("/api/routing/places");
    expect(new URL(request.url).search).toBe(""); // never in the URL
    expect(await request.json()).toEqual({ query: "750 Osborne St" });

    const matches = await screen.findByRole("list", { name: "Matching places" });
    expect(matches).toHaveTextContent("750 Osborne Street, Fort Rouge");
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "The Forks, Downtown" }));

    expect(onPick).toHaveBeenCalledWith([-97.1306, 49.8875]);
    expect(screen.queryByRole("list", { name: "Matching places" })).not.toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Address or place" })).toHaveValue(""); // not kept
  });

  it("is one field: it shows the chosen area, and clears for typing when tapped", async () => {
    const onLocate = vi.fn();
    renderSearch(vi.fn(), "Fort Rouge", onLocate);
    const field = screen.getByRole("searchbox", { name: "Address or place" });

    expect(screen.getByText("Pickup area")).toBeInTheDocument();
    expect(field).toHaveValue("Fort Rouge");
    // Search only appears once something is typed.
    expect(screen.queryByRole("button", { name: "Search" })).not.toBeInTheDocument();

    await userEvent.click(field);
    expect(field).toHaveValue("");
    expect(field).toHaveAttribute("placeholder", "Fort Rouge"); // still says what's chosen

    await userEvent.type(field, "Osb");
    expect(screen.getByRole("button", { name: "Search" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(field).toHaveValue("Fort Rouge"); // nothing picked, so the area is back

    await userEvent.click(screen.getByRole("button", { name: "Use my location" }));
    expect(onLocate).toHaveBeenCalledOnce();
  });

  it("drops a half-typed address when the area is chosen another way (#513)", async () => {
    const props = { label: "Pickup area", locating: false, onLocate: vi.fn(), onPick: vi.fn() };
    const { rerender } = renderWithProviders(<AddressSearch {...props} chosen="Fort Rouge" point={[-97.14, 49.87]} />);
    const field = screen.getByRole("searchbox", { name: "Address or place" });

    await userEvent.type(field, "750 Osborne");
    await userEvent.tab(); // there's text, so the draft stays while the student taps the map
    expect(field).toHaveValue("750 Osborne");

    // A map tap in the same neighbourhood: a new point, the same name.
    rerender(<AddressSearch {...props} chosen="Fort Rouge" point={[-97.15, 49.87]} />);
    expect(screen.getByRole("searchbox", { name: "Address or place" })).toHaveValue("Fort Rouge");
    expect(screen.queryByRole("button", { name: "Search" })).not.toBeInTheDocument();
  });

  it("drops it even when the new selection has the same coordinates (Use my location again)", async () => {
    const props = { label: "Pickup area", chosen: "Fort Rouge", locating: false, onLocate: vi.fn(), onPick: vi.fn() };
    const { rerender } = renderWithProviders(<AddressSearch {...props} point={[-97.14, 49.87]} />);

    await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), "750 Osborne");
    await userEvent.tab();

    // The same spot again, as a new selection.
    rerender(<AddressSearch {...props} point={[-97.14, 49.87]} />);
    expect(screen.getByRole("searchbox", { name: "Address or place" })).toHaveValue("Fort Rouge");
  });

  it("keeps what's being typed when the page re-renders with the same selection", async () => {
    const point: [number, number] = [-97.14, 49.87];
    const props = { label: "Pickup area", chosen: "Fort Rouge", locating: false, onLocate: vi.fn(), onPick: vi.fn(), point };
    const { rerender } = renderWithProviders(<AddressSearch {...props} />);

    await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), "750 Osb");
    rerender(<AddressSearch {...props} locating />);

    expect(screen.getByRole("searchbox", { name: "Address or place" })).toHaveValue("750 Osb");
  });

  it("shows the chosen area again when the student leaves the field without typing", async () => {
    renderSearch(vi.fn(), "Fort Rouge");
    const field = screen.getByRole("searchbox", { name: "Address or place" });

    await userEvent.click(field);
    await userEvent.tab();

    expect(field).toHaveValue("Fort Rouge");
  });

  it("pressing Enter searches too", async () => {
    const fetchSpy = mockFetch({ status: 200, body: { places: [osborne] } });
    renderSearch();

    await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), "750 Osborne{Enter}");

    expect(await screen.findByRole("button", { name: osborne.label })).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("asks for more than a couple of letters, without looking anything up", async () => {
    const fetchSpy = mockFetch();
    renderSearch();

    await search("ab");

    expect(screen.getByRole("status")).toHaveTextContent(TOO_SHORT_MESSAGE);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("says when nothing in Winnipeg matched, and that the map still works", async () => {
    mockFetch({ status: 200, body: { places: [] } });
    renderSearch();

    await search("123 Nowhere Rd");

    expect(await screen.findByText(NOT_FOUND_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Matching places" })).not.toBeInTheDocument();
  });

  it("says when the lookup is down", async () => {
    mockFetch({ status: 503, body: problem(503, "geocoding_unavailable", "Down") });
    renderSearch();

    await search("750 Osborne St");

    expect(await screen.findByText(/can't look up addresses right now/)).toBeInTheDocument();
  });

  it("says when offline", async () => {
    mockFetch(OFFLINE);
    renderSearch();

    await search("750 Osborne St");

    expect(await screen.findByText("Check your connection and try again.")).toBeInTheDocument();
  });

  it("hides the old matches when the student types again", async () => {
    mockFetch({ status: 200, body: { places: [osborne, forks] } });
    renderSearch();

    await search("750 Osborne");
    await screen.findByRole("list", { name: "Matching places" });
    await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), " St");

    expect(screen.queryByRole("list", { name: "Matching places" })).not.toBeInTheDocument();
  });

  it("clears the message when the student types again", async () => {
    mockFetch({ status: 200, body: { places: [] } });
    renderSearch();

    await search("123 Nowhere Rd");
    await screen.findByText(NOT_FOUND_MESSAGE);
    await userEvent.type(screen.getByRole("searchbox", { name: "Address or place" }), "x");

    expect(screen.queryByText(NOT_FOUND_MESSAGE)).not.toBeInTheDocument();
  });
});
