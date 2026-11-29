import { describe, expect, it } from "vitest";

import {
  type ChatMember,
  type ChatMessage,
  chatHref,
  formatSentAt,
  lastId,
  looksLikePhoneNumber,
  membersLine,
  mergeMessages,
  myRole,
  quickReplies,
  sendError,
} from "./chat";

const message = (id: number, changes: Partial<ChatMessage> = {}): ChatMessage => ({
  id,
  kind: "message",
  senderId: "u1",
  senderName: "Andrew",
  senderRole: "driver",
  body: `Message ${id}`,
  sentAt: new Date(2026, 11, 2, 7, 40 + id).toISOString(),
  mine: false,
  ...changes,
});

const members: ChatMember[] = [
  { userId: "noor", firstName: "Noor", role: "rider" },
  { userId: "maya", firstName: "Maya", role: "rider" },
  { userId: "andrew", firstName: "Andrew", role: "driver" },
];

describe("trip chat", () => {
  it("links to the trip's chat", () => {
    expect(chatHref("t1")).toBe("/trips/t1/chat");
  });

  it("adds newer messages once, in order", () => {
    const merged = mergeMessages([message(1), message(2)], [message(2), message(4), message(3)]);
    expect(merged.map((m) => m.id)).toEqual([1, 2, 3, 4]);
    expect(lastId(merged)).toBe(4);
    expect(lastId([])).toBeUndefined();
  });

  it("names the members with the driver first and you last", () => {
    expect(membersLine(members, "maya")).toBe("Andrew (driver), Noor, you");
    expect(membersLine(members, "andrew")).toBe("Noor, Maya, you");
    expect(myRole(members, "andrew")).toBe("driver");
    expect(myRole(members, "maya")).toBe("rider");
    expect(myRole(members, "someone")).toBeUndefined();
  });

  it("shows the time, yesterday, or the date", () => {
    const now = new Date(2026, 11, 2, 8, 0);
    expect(formatSentAt(new Date(2026, 11, 2, 7, 41).toISOString(), now)).toBe("7:41 AM");
    expect(formatSentAt(new Date(2026, 11, 1, 21, 10).toISOString(), now)).toBe("9:10 PM yesterday");
    expect(formatSentAt(new Date(2026, 10, 30, 21, 10).toISOString(), now)).toBe("Mon, Nov 30 · 9:10 PM");
  });

  it("spots phone numbers but not times or plates", () => {
    expect(looksLikePhoneNumber("text me at 204-555-0134")).toBe(true);
    expect(looksLikePhoneNumber("(204) 555 0134")).toBe(true);
    expect(looksLikePhoneNumber("+1 204.555.0134")).toBe(true);
    expect(looksLikePhoneNumber("2045550134")).toBe(true);
    expect(looksLikePhoneNumber("Pickup at 7:52, plate GDR 418")).toBe(false);
    expect(looksLikePhoneNumber("Running 2 min late")).toBe(false);
  });

  it("offers quick replies for each side", () => {
    expect(quickReplies("rider")).toContain("I'm at the pickup");
    expect(quickReplies("driver")).toContain("Leaving now");
    expect(quickReplies(undefined)).toEqual([]);
  });

  it("explains a failed send", () => {
    expect(sendError("chat_closed")).toMatch(/read-only/);
    expect(sendError("invalid_input")).toMatch(/1 to 500 characters/);
    expect(sendError("whatever")).toMatch(/wasn't sent/);
  });
});
