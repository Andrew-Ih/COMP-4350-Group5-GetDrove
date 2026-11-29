import { act, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { endSession, getAccessToken, startSession } from "@/shared/api";
import { mockFetch, renderWithProviders } from "@/shared/testing/render";

import { CheckEmail } from "./CheckEmail";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: vi.fn() }) }));

const TOKEN = { accessToken: "verified-token", tokenType: "Bearer", expiresIn: 900 };

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  endSession();
});

function showPage() {
  renderWithProviders(<CheckEmail email="ada@myumanitoba.ca" onStartOver={vi.fn()} />);
}

describe("CheckEmail", () => {
  it("waits for the email to be verified, offering a way in from another device", () => {
    showPage();

    expect(screen.getByRole("heading", { name: "Check your email" })).toBeInTheDocument();
    expect(screen.getByText(/this page moves on by itself/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(replace).not.toHaveBeenCalled();
  });

  it("moves on to the rider home as soon as the student is logged in (the verify tab)", () => {
    showPage();

    act(() => startSession(TOKEN));

    expect(replace).toHaveBeenCalledWith("/ride");
  });

  it("looks for a session when the student comes back to the tab", async () => {
    const fetchSpy = mockFetch({ status: 200, body: TOKEN });
    showPage();

    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    const request = fetchSpy.mock.calls[0]?.[0];
    expect(String(request instanceof Request ? request.url : request)).toMatch(/\/accounts\/auth\/refresh$/);
    await vi.waitFor(() => expect(getAccessToken()).toBe("verified-token"));
    expect(replace).toHaveBeenCalledWith("/ride");
  });

  it("stays put when coming back before verifying", async () => {
    mockFetch({ status: 401, body: { status: 401, code: "invalid_refresh_token", detail: "Log in again." } });
    showPage();

    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    expect(replace).not.toHaveBeenCalled();
  });
});
