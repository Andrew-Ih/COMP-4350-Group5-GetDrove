import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import { BlockedPeople } from "./BlockedPeople";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/account/blocked",
}));

const maya = { id: "1", email: "maya@myumanitoba.ca", firstName: "Maya", lastName: "Singh", emailVerified: true, roles: ["user"] };
const sam = { userId: "u9", firstName: "Sam", blockedAt: new Date(2026, 10, 25, 9).toISOString() };
const liam = { userId: "u2", firstName: "Liam", blockedAt: new Date(2026, 11, 3, 9).toISOString() };

afterEach(() => vi.restoreAllMocks());

describe("BlockedPeople", () => {
  it("lists the people blocked and unblocks one", async () => {
    const user = userEvent.setup();
    let items = [liam, sam];
    const fetchSpy = mockApi({
      "/accounts/me": { status: 200, body: maya },
      "/blocks": () => ({ status: 200, body: { items } }),
      "/blocks/u2": () => {
        items = [sam];
        return { status: 204 };
      },
    });
    renderWithProviders(<BlockedPeople />);

    const list = await screen.findByRole("list", { name: "Blocked people" });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      expect.stringContaining("LiamBlocked Dec 3"),
      expect.stringContaining("SamBlocked Nov 25"),
    ]);

    await user.click(screen.getByRole("button", { name: "Unblock Liam" }));
    expect(await screen.findByText("Liam is unblocked.")).toBeInTheDocument();
    expect(await within(list).findAllByRole("listitem")).toHaveLength(1);
    const methods = fetchSpy.mock.calls.map(([input]) => `${(input as Request).method} ${new URL((input as Request).url).pathname}`);
    expect(methods).toContain("DELETE /api/accounts/blocks/u2");
  });

  it("says when nobody is blocked", async () => {
    mockApi({ "/accounts/me": { status: 200, body: maya }, "/blocks": { status: 200, body: { items: [] } } });
    renderWithProviders(<BlockedPeople />);

    expect(await screen.findByText(/You haven't blocked anyone/)).toBeInTheDocument();
  });

  it("offers to try again when the list can't load", async () => {
    mockApi({ "/accounts/me": { status: 200, body: maya }, "/blocks": { status: 501, body: problem(501, "not_implemented", "Not implemented yet") } });
    renderWithProviders(<BlockedPeople />);

    expect(await screen.findByText("We couldn't load the people you've blocked.", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
