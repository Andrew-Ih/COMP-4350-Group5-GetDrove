import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { endSession, getAccessToken } from "@/shared/api";
import { mockFetch, OFFLINE, problem, renderWithProviders } from "@/shared/testing/render";

import { VerifyEmail } from "./VerifyEmail";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: vi.fn() }) }));

/** POST /auth/verify logs the student in (ADR 0028): the same body as /auth/login. */
const LOGGED_IN = { status: 200, body: { accessToken: "verified-token", tokenType: "Bearer", expiresIn: 900 } };

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  endSession();
});

/** Opens the page and presses the button, as the student does. */
async function verifyWith(token: string) {
  renderWithProviders(<VerifyEmail token={token} />);
  await userEvent.click(screen.getByRole("button", { name: "Verify my email" }));
}

describe("VerifyEmail", () => {
  it("doesn't use the link until the student presses Verify, so email scanners can't", async () => {
    const fetchSpy = mockFetch(LOGGED_IN);
    renderWithProviders(<VerifyEmail token="abc123" />);

    expect(screen.getByRole("heading", { name: "Verify your UofM email" })).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("sends the token once, logs the student in and takes them to the rider home", async () => {
    const fetchSpy = mockFetch(LOGGED_IN);
    await verifyWith("abc123");

    expect(await screen.findByRole("heading", { name: "You're verified" })).toBeInTheDocument();
    expect(getAccessToken()).toBe("verified-token");
    expect(replace).toHaveBeenCalledWith("/ride");
    expect(screen.getByRole("link", { name: "Continue" })).toHaveAttribute("href", "/ride");
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(await (fetchSpy.mock.calls[0]?.[0] as Request).json()).toEqual({ token: "abc123" });
  });

  it("asks to check the connection when offline, and can try again", async () => {
    const fetchSpy = mockFetch(OFFLINE, LOGGED_IN);
    await verifyWith("abc123");

    expect(await screen.findByRole("heading", { name: "We couldn't verify your email" })).toBeInTheDocument();
    expect(screen.getByText("We couldn't reach GetDrove.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Check your connection and try again.");

    await userEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("heading", { name: "You're verified" })).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledTimes(2);
  });

  it("offers a new link when the old one has expired", async () => {
    mockFetch(
      { status: 410, body: problem(410, "token_expired", "This link has expired") },
      { status: 202, body: null },
    );
    await verifyWith("old");

    expect(await screen.findByRole("heading", { name: "This link has expired" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("UofM email"), "ada@myumanitoba.ca");
    await userEvent.click(screen.getByRole("button", { name: "Send a new link" }));

    expect(await screen.findByText(/a new link is on its way/)).toBeInTheDocument();
  });

  it("explains a used link and points to log in", async () => {
    mockFetch({ status: 400, body: problem(400, "invalid_token", "This link is not valid") });
    await verifyWith("used");

    expect(await screen.findByRole("heading", { name: "This link doesn't work" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(getAccessToken()).toBeUndefined();
    expect(replace).not.toHaveBeenCalled();
  });

  it("asks for a new link when there's no token, without calling the API", () => {
    const fetchSpy = mockFetch();
    renderWithProviders(<VerifyEmail token={undefined} />);

    expect(screen.getByRole("heading", { name: "This link is incomplete" })).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
