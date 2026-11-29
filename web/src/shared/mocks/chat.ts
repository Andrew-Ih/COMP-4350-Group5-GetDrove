import { delay, http, HttpResponse } from "msw";

import type { components as Notifications } from "@/shared/api/generated/notifications";

import { maya } from "./data";
import { DEMO_TRIP_ID } from "./requests";

/**
 * Mock API for the trip chat (#62, #64), matching GET and POST
 * /api/notifications/trips/{id}/messages:
 *   - the demo trip (Maya driving Liam and Noor): /trips/66666666-6666-4666-8666-666666666666/chat
 *     Noor answers a few seconds after you post, so you can see new messages arrive.
 *   - Maya's past trip, read-only:                /trips/55555555-5555-4555-8555-555555555555/chat
 *   - someone else's trip:                        /trips/99999999-9999-4999-8999-999999999999/chat (403)
 *   - any other trip has no chat yet (404)
 */

type ChatMessage = Notifications["schemas"]["ChatMessage"];
type ChatMember = Notifications["schemas"]["ChatMember"];

export const CLOSED_CHAT_TRIP_ID = "55555555-5555-4555-8555-555555555555";
export const OTHERS_TRIP_ID = "99999999-9999-4999-8999-999999999999";
/** How long Noor takes to answer. */
export const REPLY_AFTER_MS = 5_000;

const LIAM = { userId: "b1b1b1b1-0000-4000-8000-000000000004", firstName: "Liam", role: "rider" } satisfies ChatMember;
const NOOR = { userId: "b1b1b1b1-0000-4000-8000-000000000005", firstName: "Noor", role: "rider" } satisfies ChatMember;
const MAYA = { userId: maya.id, firstName: maya.firstName, role: "driver" } satisfies ChatMember;
const MINUTE = 60_000;

type Stored = Omit<ChatMessage, "mine"> & { visibleAt: number };

function from(member: ChatMember, id: number, body: string, minutesAgo: number): Stored {
  const at = Date.now() - minutesAgo * MINUTE;
  return { id, kind: "message", senderId: member.userId, senderName: member.firstName, senderRole: member.role, body, sentAt: new Date(at).toISOString(), visibleAt: at };
}

function system(id: number, body: string, minutesAgo: number): Stored {
  const at = Date.now() - minutesAgo * MINUTE;
  return { id, kind: "system", senderId: null, senderName: null, senderRole: null, body, sentAt: new Date(at).toISOString(), visibleAt: at };
}

type Chat = { members: ChatMember[]; messages: Stored[]; closed: boolean; replies: Stored[] };

function demoChats(): Map<string, Chat> {
  return new Map([
    [
      DEMO_TRIP_ID,
      {
        members: [MAYA, LIAM, NOOR],
        closed: false,
        messages: [
          system(1, "Maya accepted Liam and Noor", 11 * 60),
          from(NOOR, 2, "Thanks! I'll be at Pembina & Bishop Grandin in a red parka.", 30),
          from(LIAM, 3, "See you at Osborne & Grant.", 25),
        ],
        replies: [],
      },
    ],
    [
      CLOSED_CHAT_TRIP_ID,
      {
        members: [MAYA, NOOR],
        closed: true,
        messages: [system(1, "Maya accepted Noor", 3 * 24 * 60), from(NOOR, 2, "Thanks for the ride!", 2 * 24 * 60)],
        replies: [],
      },
    ],
  ]);
}

let chats = demoChats();

/** Starts the mock chats over, for tests. */
export function resetChats() {
  chats = demoChats();
}

function problem(status: number, code: string, detail: string, instance: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, detail, instance, code, requestId: "mock" },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

function findChat(tripId: string, instance: string) {
  if (tripId === OTHERS_TRIP_ID) {
    return problem(403, "not_a_member", "Only the trip's driver and its accepted riders can use its chat", instance);
  }
  return chats.get(tripId) ?? problem(404, "chat_not_found", "No chat for this trip", instance);
}

/**
 * Replies that are due join the chat now and get the next id then, like a real message
 * posted at that moment. (Numbering them when they're scheduled would give them an id
 * lower than messages sent in between, which a real server never does.)
 */
function deliverDueReplies(chat: Chat, now: number) {
  const due = chat.replies.filter((r) => r.visibleAt <= now);
  chat.replies = chat.replies.filter((r) => r.visibleAt > now);
  for (const reply of due) chat.messages.push({ ...reply, id: (chat.messages.at(-1)?.id ?? 0) + 1 });
}

function shown(stored: Stored): ChatMessage {
  const message: Partial<Stored> = { ...stored };
  delete message.visibleAt;
  return { ...(message as Omit<Stored, "visibleAt">), mine: stored.senderId === maya.id };
}

export const chatHandlers = [
  http.get("*/api/notifications/trips/:tripId/messages", async ({ params, request }) => {
    await delay(100);
    const tripId = String(params.tripId);
    const chat = findChat(tripId, `/trips/${tripId}/messages`);
    if (chat instanceof Response) return chat;
    const url = new URL(request.url);
    const after = Number(url.searchParams.get("after") ?? 0);
    const limit = Number(url.searchParams.get("limit") ?? 50);
    deliverDueReplies(chat, Date.now());
    const messages = chat.messages.filter((m) => m.id > after).slice(0, limit).map(shown);
    return HttpResponse.json({ members: chat.members, messages, closed: chat.closed });
  }),

  http.post("*/api/notifications/trips/:tripId/messages", async ({ params, request }) => {
    await delay(200);
    const tripId = String(params.tripId);
    const instance = `/trips/${tripId}/messages`;
    const chat = findChat(tripId, instance);
    if (chat instanceof Response) return chat;
    if (chat.closed) return problem(409, "chat_closed", "The trip completed or was cancelled; the chat is read-only", instance);
    const { body } = (await request.json()) as Notifications["schemas"]["PostChatMessage"];
    const text = body.trim();
    if (text.length < 1 || text.length > 500) return problem(422, "invalid_input", "Invalid input", instance);
    const now = Date.now();
    deliverDueReplies(chat, now);
    const sent: Stored = { ...from(MAYA, (chat.messages.at(-1)?.id ?? 0) + 1, text, 0), visibleAt: now };
    chat.messages.push(sent);
    // Noor answers a little later; it's numbered when it arrives, and the next poll picks it up.
    chat.replies.push({ ...from(NOOR, 0, "👍 Got it.", 0), sentAt: new Date(now + REPLY_AFTER_MS).toISOString(), visibleAt: now + REPLY_AFTER_MS });
    return HttpResponse.json(shown(sent), { status: 201 });
  }),
];
