import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import { ReportOrBlock } from "./ReportOrBlock";

const sent = (fetchSpy: ReturnType<typeof mockApi>) =>
  Promise.all(
    fetchSpy.mock.calls
      .map(([input]) => input as Request)
      .map(async (request) => ({ method: request.method, path: new URL(request.url).pathname, body: request.body ? await request.clone().json() : undefined })),
  );

afterEach(() => vi.restoreAllMocks());

describe("ReportOrBlock", () => {
  it("reports someone with a reason and details, then offers to block them too", async () => {
    const user = userEvent.setup();
    const fetchSpy = mockApi({ "/reports": { status: 201, body: { id: "r1", createdAt: "2026-12-04T15:00:00Z" } } });
    renderWithProviders(<ReportOrBlock userId="u1" firstName="Andrew" role="driver" tripId="t1" />);

    await user.click(screen.getByRole("button", { name: "Report or block Andrew" }));
    const dialog = screen.getByRole("dialog", { name: "Report or block Andrew" });
    expect(dialog).toHaveTextContent("Andrew isn't told either way.");
    await user.click(within(dialog).getByRole("button", { name: /^Report Andrew/ }));

    const form = screen.getByRole("dialog", { name: "Report Andrew" });
    const submit = within(form).getByRole("button", { name: "Send report" });
    expect(submit).toBeDisabled();
    await user.click(within(form).getByRole("radio", { name: "Unsafe driving" }));
    await user.type(within(form).getByRole("textbox", { name: /Tell us more/ }), "  Ran a red light  ");
    await user.click(submit);

    const done = await screen.findByRole("dialog", { name: "Thanks for telling us" });
    expect(within(done).getByRole("button", { name: "Done" })).toHaveFocus();
    expect(await sent(fetchSpy)).toEqual([
      { method: "POST", path: "/api/accounts/reports", body: { userId: "u1", tripId: "t1", reason: "unsafe_driving", details: "Ran a red light" } },
    ]);
    expect(within(done).getByRole("button", { name: "Block Andrew too" })).toBeInTheDocument();
  });

  it("doesn't offer unsafe driving about a rider", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ReportOrBlock userId="u2" firstName="Liam" role="rider" look="compact" />);

    expect(screen.getByRole("button", { name: "Report or block Liam" })).toHaveTextContent("Report");
    await user.click(screen.getByRole("button", { name: "Report or block Liam" }));
    await user.click(screen.getByRole("button", { name: /^Report Liam/ }));
    expect(screen.queryByRole("radio", { name: "Unsafe driving" })).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Didn't show up" })).toBeInTheDocument();
  });

  it("blocks someone after confirming, and links to the blocked list", async () => {
    const user = userEvent.setup();
    const fetchSpy = mockApi({ "/blocks/u2": { status: 204 } });
    renderWithProviders(<ReportOrBlock userId="u2" firstName="Liam" role="rider" />);

    await user.click(screen.getByRole("button", { name: "Report or block Liam" }));
    await user.click(screen.getByRole("button", { name: /^Block Liam/ }));
    const confirm = screen.getByRole("dialog", { name: "Block Liam?" });
    await user.click(within(confirm).getByRole("button", { name: "Block Liam" }));

    const done = await screen.findByRole("dialog", { name: "Liam is blocked" });
    expect(within(done).getByRole("link", { name: "Blocked people" })).toHaveAttribute("href", "/account/blocked");
    expect((await sent(fetchSpy)).map(({ method, path }) => `${method} ${path}`)).toEqual(["PUT /api/accounts/blocks/u2"]);

    await user.click(within(done).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Report or block Liam" })).toHaveFocus();
  });

  it("says when blocking fails, and Back returns to the choice", async () => {
    const user = userEvent.setup();
    mockApi({ "/blocks/u2": { status: 500, body: problem(500, "unexpected_error", "Something went wrong") } });
    renderWithProviders(<ReportOrBlock userId="u2" firstName="Liam" />);

    await user.click(screen.getByRole("button", { name: "Report or block Liam" }));
    await user.click(screen.getByRole("button", { name: /^Block Liam/ }));
    await user.click(screen.getByRole("button", { name: "Block Liam" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't block Liam. Try again.");

    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("dialog", { name: "Report or block Liam" })).toBeInTheDocument();
  });

  it("closes with Escape", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ReportOrBlock userId="u2" firstName="Liam" />);

    await user.click(screen.getByRole("button", { name: "Report or block Liam" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
