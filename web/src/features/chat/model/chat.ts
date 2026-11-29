import type { components } from "@/shared/api/generated/notifications";

/** The trip chat (#60, #62): GET and POST /api/notifications/trips/{id}/messages. */
export type ChatPage = components["schemas"]["ChatPage"];
export type ChatMessage = components["schemas"]["ChatMessage"];
export type ChatMember = components["schemas"]["ChatMember"];

/** How often an open chat asks for new messages. Polling, not WebSockets (ADR 0018). */
export const CHAT_POLL_MS = 4_000;
/** Most messages the API returns at once. */
export const CHAT_PAGE_SIZE = 100;
/** The longest message the API takes, after trimming. */
export const MAX_MESSAGE_LENGTH = 500;

/** The chat for one trip, for its driver and its accepted riders. */
export function chatHref(tripId: string): string {
  return `/trips/${tripId}/chat`;
}

/** Adds newer messages after the ones already shown, skipping any already there. */
export function mergeMessages(shown: readonly ChatMessage[], newer: readonly ChatMessage[]): ChatMessage[] {
  const seen = new Set(shown.map((m) => m.id));
  return [...shown, ...newer.filter((m) => !seen.has(m.id))].sort((a, b) => a.id - b.id);
}

/** The newest message's id, to ask only for messages after it. */
export function lastId(messages: readonly ChatMessage[]): number | undefined {
  return messages.at(-1)?.id;
}

/** "Andrew (driver), Noor, you": the driver first, then the riders, then you. */
export function membersLine(members: readonly ChatMember[], myId: string | undefined): string {
  const others = members.filter((m) => m.userId !== myId);
  const sorted = [...others.filter((m) => m.role === "driver"), ...others.filter((m) => m.role !== "driver")];
  const names = sorted.map((m) => (m.role === "driver" ? `${m.firstName} (driver)` : m.firstName));
  if (members.some((m) => m.userId === myId)) names.push("you");
  return names.join(", ");
}

/** Whether the logged-in user drives this trip, for the way back and the quick replies. */
export function myRole(members: readonly ChatMember[], myId: string | undefined): "driver" | "rider" | undefined {
  return members.find((m) => m.userId === myId)?.role;
}

function clock(date: Date): string {
  const hours = date.getHours();
  return `${hours % 12 || 12}:${String(date.getMinutes()).padStart(2, "0")} ${hours < 12 ? "AM" : "PM"}`;
}

/** "7:41 AM" today, "9:10 PM yesterday", or "Tue, Dec 1 · 9:10 PM" before that. */
export function formatSentAt(iso: string, now: Date = new Date()): string {
  const sent = new Date(iso);
  const days = Math.round(
    (new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() -
      new Date(sent.getFullYear(), sent.getMonth(), sent.getDate()).getTime()) /
      86_400_000,
  );
  if (days === 0) return clock(sent);
  if (days === 1) return `${clock(sent)} yesterday`;
  return `${sent.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })} · ${clock(sent)}`;
}

/**
 * Something that looks like a phone number (10 digits, with or without +1, spaces, dots,
 * dashes or brackets). The chat keeps everyone's number private, so it isn't sent.
 */
export function looksLikePhoneNumber(text: string): boolean {
  return /(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b/.test(text);
}

/** One-tap messages for the moments that come up most. */
export function quickReplies(role: "driver" | "rider" | undefined): string[] {
  if (role === "driver") return ["Leaving now", "Running 2 min late", "I'm here"];
  if (role === "rider") return ["I'm at the pickup", "Running 2 min late"];
  return [];
}

/**
 * Errors that mean this chat isn't yours (or doesn't exist): asking again won't change it,
 * so polling stops and the chat is hidden. Anything else (offline, a server error) passes.
 */
export function isFinalChatError(code: string | undefined): boolean {
  return code === "not_a_member" || code === "chat_not_found";
}

/** What a failed send means, by the contract's codes. */
export function sendError(code: string): string {
  switch (code) {
    case "chat_closed":
      return "The trip is over, so the chat is read-only now.";
    case "not_a_member":
      return "You're no longer on this trip, so you can't post here.";
    case "invalid_input":
      return `Messages can be 1 to ${MAX_MESSAGE_LENGTH} characters.`;
    case "network_error":
      return "You're offline. Your message wasn't sent; try again.";
    default:
      return "Your message wasn't sent. Try again.";
  }
}
