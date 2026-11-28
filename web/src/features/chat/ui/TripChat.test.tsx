import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, problem, renderWithProviders } from "@/shared/testing/render";

import type { ChatMessage, ChatPage } from "../model/chat";
import { TripChat } from "./TripChat";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/trips/t1/chat",
}));

// Polls every 50 ms instead of every 4 s, so tests don't wait.
vi.mock("../model/chat", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../model/chat")>()),
  CHAT_POLL_MS: 50,
}));

// The real map needs WebGL.
vi.mock("@/shared/map", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/shared/map")>()),
  MapView: () => <div aria-label="map" />,
}));

const TRIP_ID = "t1";
const maya = { id: "maya", email: "maya@myumanitoba.ca", firstName: "Maya", lastName: "Singh", emailVerified: true, roles: ["user"] };

const message = (id: number, changes: Partial<ChatMessage> = {}): ChatMessage => ({
  id,
  kind: "message",
  senderId: "andrew",
  senderName: "Andrew",
  senderRole: "driver",
  body: `Message ${id}`,
  sentAt: new Date().toISOString(),
  mine: false,
  ...changes,
});

const page = (changes: Partial<ChatPage> = {}): ChatPage => ({
  members: [
    { userId: "andrew", firstName: "Andrew", role: "driver" },
    { userId: "noor", firstName: "Noor", role: "rider" },
    { userId: "maya", firstName: "Maya", role: "rider" },
  ],
  messages: [
    message(1, { kind: "system", senderId: null, senderName: null, senderRole: null, body: "Andrew accepted Noor and you" }),
    message(2, { body: "Leaving now. River Ave is icy." }),
    message(3, { senderId: "noor", senderName: "Noor", senderRole: "rider", body: "Red parka at Pembina." }),
  ],
  closed: false,
  ...changes,
});

type Answer = { status: number; body?: unknown };

function api(list: Answer | ((url: URL) => Answer)) {
  return mockApi({
    "/accounts/me": { status: 200, body: maya },
    "/geometry": { status: 404, body: problem(404, "route_not_found", "no") },
    [`/trips/${TRIP_ID}/messages`]: (url) => (typeof list === "function" ? list(url) : list),
  });
}

const messages = () => screen.getByRole("list", { name: "Messages" });

afterEach(() => vi.restoreAllMocks());

describe("TripChat", () => {
  it("shows the members and the messages, each with its sender", async () => {
    api({ status: 200, body: page() });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    expect(await screen.findByText("Andrew (driver), Noor, you")).toBeInTheDocument();
    expect(within(messages()).getByText(/Andrew accepted Noor and you/)).toBeInTheDocument();
    expect(within(messages()).getByText("Leaving now. River Ave is icy.")).toBeInTheDocument();
    expect(within(messages()).getByText("Red parka at Pembina.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to the trip" })).toHaveAttribute("href", "/ride/trip/t1/day");
    expect(screen.getByRole("button", { name: "I'm at the pickup" })).toBeInTheDocument();
  });

  it("asks only for newer messages while open, and adds them", async () => {
    const afters: (string | null)[] = [];
    api((url) => {
      afters.push(url.searchParams.get("after"));
      return { status: 200, body: afters.length === 1 ? page() : page({ messages: afters.length === 2 ? [message(4, { body: "Two minutes away" })] : [] }) };
    });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    expect(await screen.findByText("Two minutes away")).toBeInTheDocument();
    expect(afters[0]).toBeNull();
    expect(afters[1]).toBe("3");
    await waitFor(() => expect(afters[2]).toBe("4"));
    expect(within(messages()).getAllByRole("listitem")).toHaveLength(4);
  });

  it("stops asking once you leave the chat", async () => {
    const fetchSpy = api({ status: 200, body: page() });
    const { unmount } = renderWithProviders(<TripChat tripId={TRIP_ID} />);
    await screen.findByText("Leaving now. River Ave is icy.");
    unmount();
    const calls = fetchSpy.mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 200));
    expect(fetchSpy.mock.calls.length).toBe(calls);
  });

  it("sends a message and shows it as yours", async () => {
    const user = userEvent.setup();
    const sent = message(4, { senderId: "maya", senderName: "Maya", senderRole: "rider", body: "Walking over now", mine: true });
    const fetchSpy = api({ status: 200, body: page() });
    fetchSpy.mockImplementation(async (input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(String(input));
      const path = new URL(request.url).pathname;
      const json = (status: number, body: unknown) =>
        new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
      if (path.endsWith("/accounts/me")) return json(200, maya);
      if (path.endsWith("/messages") && request.method === "POST") return json(201, sent);
      if (path.endsWith("/messages")) return json(200, new URL(request.url).searchParams.has("after") ? page({ messages: [] }) : page());
      return json(404, problem(404, "route_not_found", "no"));
    });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    await user.type(await screen.findByLabelText("Message the group"), "Walking over now");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await within(messages()).findByText("Walking over now")).toBeInTheDocument();
    expect(within(messages()).getByText("You")).toBeInTheDocument();
    expect(screen.getByLabelText("Message the group")).toHaveValue("");
  });

  it("follows new messages at the bottom, but not while you've scrolled up, except your own", async () => {
    let polls = 0;
    const incoming = [message(4, { body: "First new one" }), message(5, { body: "Second new one" })];
    const fetchSpy = api(() => {
      polls += 1;
      return { status: 200, body: polls === 1 ? page() : page({ messages: [] }) };
    });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);
    await screen.findByText("Red parka at Pembina.");

    // jsdom doesn't lay anything out, so give the list a size and a scroll position.
    const box = screen.getByTestId("chat-scroll");
    let top = 0;
    Object.defineProperty(box, "scrollHeight", { configurable: true, get: () => 1000 });
    Object.defineProperty(box, "clientHeight", { configurable: true, get: () => 300 });
    Object.defineProperty(box, "scrollTop", { configurable: true, get: () => top, set: (value: number) => (top = value) });

    // At the bottom: a new message brings the list down.
    fetchSpy.mockClear();
    let next = [incoming[0]!];
    const answer = async (input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(String(input));
      const path = new URL(request.url).pathname;
      const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
      if (path.endsWith("/accounts/me")) return json(200, maya);
      if (path.endsWith("/messages") && request.method === "POST") {
        return json(201, message(6, { senderId: "maya", senderName: "Maya", senderRole: "rider", body: "On my way", mine: true }));
      }
      if (path.endsWith("/messages")) {
        const body = page({ messages: next });
        next = [];
        return json(200, body);
      }
      return json(404, problem(404, "route_not_found", "no"));
    };
    fetchSpy.mockImplementation(answer);
    top = 700;
    fireEvent.scroll(box);
    expect(await screen.findByText("First new one")).toBeInTheDocument();
    await waitFor(() => expect(top).toBe(1000));

    // Scrolled up to read: the next one doesn't move the list.
    top = 100;
    fireEvent.scroll(box);
    next = [incoming[1]!];
    expect(await screen.findByText("Second new one")).toBeInTheDocument();
    expect(top).toBe(100);

    // Sending your own always brings you down to it.
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Message the group"), "On my way");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("On my way")).toBeInTheDocument();
    await waitFor(() => expect(top).toBe(1000));
  });

  it("won't send a phone number", async () => {
    const user = userEvent.setup();
    api({ status: 200, body: page() });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    await user.type(await screen.findByLabelText("Message the group"), "text me 204-555-0134");
    expect(screen.getByText(/Phone numbers aren't shared in GetDrove/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("is read-only once the trip is over, and stops asking", async () => {
    const fetchSpy = api({ status: 200, body: page({ closed: true }) });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    expect(await screen.findByText(/the chat is read-only/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Message the group")).not.toBeInTheDocument();
    const calls = fetchSpy.mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 200));
    expect(fetchSpy.mock.calls.length).toBe(calls);
  });

  it("tells someone outside the trip they can't read it", async () => {
    api({ status: 403, body: problem(403, "not_a_member", "no") });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "This chat is for the trip's members" })).toBeInTheDocument();
  });

  it("says when there's no chat yet", async () => {
    api({ status: 404, body: problem(404, "chat_not_found", "no") });
    renderWithProviders(<TripChat tripId={TRIP_ID} />);

    expect(await screen.findByRole("heading", { name: "No chat yet" })).toBeInTheDocument();
  });
});
