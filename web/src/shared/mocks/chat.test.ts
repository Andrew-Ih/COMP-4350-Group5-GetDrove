// @vitest-environment node

import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { CLOSED_CHAT_TRIP_ID, OTHERS_TRIP_ID, REPLY_AFTER_MS, resetChats } from "./chat";
import { DEMO_TRIP_ID } from "./requests";
import { server } from "./server";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => resetChats());
afterEach(() => {
  server.resetHandlers();
  vi.useRealTimers();
});
afterAll(() => server.close());

const url = (tripId: string, after?: number) =>
  `http://localhost/api/notifications/trips/${tripId}/messages${after === undefined ? "" : `?after=${after}`}`;
const post = (tripId: string, body: string) =>
  fetch(url(tripId), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ body }) });

describe("trip chat mock", () => {
  it("returns the messages, then only newer ones, and the reply a little later", async () => {
    const first = await (await fetch(url(DEMO_TRIP_ID))).json();
    expect(first.members.map((m: { firstName: string }) => m.firstName)).toEqual(["Maya", "Liam", "Noor"]);
    expect(first.messages[0].kind).toBe("system");

    const sent = await (await post(DEMO_TRIP_ID, "  Leaving now  ")).json();
    expect(sent).toMatchObject({ body: "Leaving now", mine: true, senderRole: "driver" });

    const newer = await (await fetch(url(DEMO_TRIP_ID, 3))).json();
    expect(newer.messages.map((m: { id: number }) => m.id)).toEqual([sent.id]);

    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(Date.now() + REPLY_AFTER_MS + 1);
    const later = await (await fetch(url(DEMO_TRIP_ID, sent.id))).json();
    expect(later.messages).toHaveLength(1);
    expect(later.messages[0]).toMatchObject({ senderName: "Noor", mine: false });
  });

  it("numbers a reply when it arrives, after messages sent in between", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    const start = Date.now();
    const first = await (await post(DEMO_TRIP_ID, "One")).json();
    vi.setSystemTime(start + 1_000);
    const second = await (await post(DEMO_TRIP_ID, "Two")).json();
    vi.setSystemTime(start + REPLY_AFTER_MS + 2_000);

    const later = await (await fetch(url(DEMO_TRIP_ID, second.id))).json();

    expect(later.messages.map((m: { senderName: string }) => m.senderName)).toEqual(["Noor", "Noor"]);
    expect(later.messages.every((m: { id: number }) => m.id > second.id && second.id > first.id)).toBe(true);
  });

  it("refuses posts to a closed chat and to someone else's trip", async () => {
    expect((await (await post(CLOSED_CHAT_TRIP_ID, "hi")).json()).code).toBe("chat_closed");
    expect((await fetch(url(OTHERS_TRIP_ID))).status).toBe(403);
    expect((await (await fetch(url("no-chat-here"))).json()).code).toBe("chat_not_found");
  });
});
