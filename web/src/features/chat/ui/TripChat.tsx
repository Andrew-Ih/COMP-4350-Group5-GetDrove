"use client";

import { ArrowLeft, ArrowUp, Lock } from "lucide-react";
import Link from "next/link";
import { type FormEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import { useCurrentUser } from "@/features/auth";
import type { ApiError } from "@/shared/api";
import { cn } from "@/shared/lib/cn";
import { CAMPUS, type LngLat, type MapMarker, type MapRoute, MapView } from "@/shared/map";
import { AppHeader, Avatar, Button, buttonStyles, MapLayout, PrivacyNote, Spinner } from "@/shared/ui";

import { useChat, useChatRoute, useSendMessage } from "../hooks/useChat";
import {
  type ChatMember,
  type ChatMessage,
  formatSentAt,
  isFinalChatError,
  looksLikePhoneNumber,
  MAX_MESSAGE_LENGTH,
  membersLine,
  myRole,
  quickReplies,
  sendError,
} from "../model/chat";

const CAMPUS_MARKER: MapMarker[] = [{ id: "campus", lngLat: CAMPUS, kind: "campus", label: "University Centre" }];

/**
 * The trip's group chat (#64, mockup 08) for its driver and accepted riders. New messages
 * are fetched every few seconds while it's open (polling, ADR 0018). Once the trip is
 * completed or cancelled it's read-only. Nobody's phone number or address is ever part of
 * it, and a message that looks like a phone number isn't sent.
 */
export function TripChat({ tripId }: { tripId: string }) {
  const me = useCurrentUser();
  const chat = useChat(tripId);
  const route = useChatRoute(tripId, chat.isSuccess);

  const routes = useMemo<MapRoute[]>(
    () => (route.data ? [{ id: "trip", coordinates: route.data.geometry.coordinates.map(([lng, lat]) => [lng, lat] as LngLat), style: "primary" }] : []),
    [route.data],
  );
  const fitTo = useMemo(
    () => (route.data ? { key: tripId, points: route.data.geometry.coordinates.map(([lng, lat]) => [lng, lat] as LngLat) } : undefined),
    [route.data, tripId],
  );

  // Removed from the trip (or the chat is gone): hide what was loaded, there's nothing to do here.
  const lost = isFinalChatError(chat.error?.code);
  const members = lost ? [] : (chat.data?.members ?? []);
  const role = myRole(members, me.data?.id);
  const back = role === "driver" ? `/drive/trips/${tripId}/day` : role === "rider" ? `/ride/trip/${tripId}/day` : "/trips";

  return (
    <>
      <AppHeader userName={me.data?.firstName ?? ""} isAdmin={me.data?.roles.includes("admin") ?? false} />
      <MapLayout
        map={<MapView routes={routes} markers={CAMPUS_MARKER} fitTo={fitTo} />}
        panel={
          <div className="flex flex-col md:h-full">
            <div className="flex shrink-0 items-center gap-3">
              <Link href={back} aria-label="Back to the trip" className="flex size-12 shrink-0 items-center justify-center rounded-full bg-surface-muted hover:bg-line">
                <ArrowLeft aria-hidden="true" className="size-5" />
              </Link>
              <div className="min-w-0 flex-1">
                <h1 className="text-2xl leading-tight">Trip chat</h1>
                {members.length > 0 && <p className="truncate text-sm text-ink-soft">{membersLine(members, me.data?.id)}</p>}
              </div>
              <Members members={members} myId={me.data?.id} />
            </div>

            {chat.status === "pending" && (
              <p className="mt-10 flex items-center justify-center gap-3 font-semibold text-ink-soft" role="status">
                <Spinner className="size-5" /> Loading the chat…
              </p>
            )}
            {chat.status === "error" && (lost || !chat.data) && (
              <LoadError error={chat.error} onRetry={() => void chat.refetch()} />
            )}
            {chat.data && !lost && (
              <>
                {chat.isRefetchError && (
                  <p role="status" className="mt-4 shrink-0 text-sm font-semibold text-ink-soft">
                    Couldn&apos;t check for new messages. Trying again…
                  </p>
                )}
                <Messages messages={chat.data.messages} />
                {chat.data.closed ? (
                  <p role="status" className="mt-4 flex shrink-0 items-center gap-2 rounded-lg bg-surface-muted px-4 py-3 font-semibold">
                    <Lock aria-hidden="true" className="size-4 shrink-0" />
                    This trip is over, so the chat is read-only.
                  </p>
                ) : (
                  <Composer tripId={tripId} role={role} />
                )}
              </>
            )}
            <PrivacyNote className="mt-3 shrink-0">Chat stays in GetDrove. Phone numbers and addresses are never shared.</PrivacyNote>
          </div>
        }
      />
    </>
  );
}

function Members({ members, myId }: { members: readonly ChatMember[]; myId: string | undefined }) {
  if (members.length === 0) return null;
  return (
    <div aria-hidden="true" className="flex -space-x-2">
      {members.map((m) => (
        <Avatar
          key={m.userId}
          name={m.firstName}
          size="sm"
          tone={m.userId === myId ? "brand" : m.role === "driver" ? "dark" : "light"}
          className="border-2 border-white"
        />
      ))}
    </div>
  );
}

/** How close to the bottom (in pixels) still counts as "at the bottom". */
const NEAR_BOTTOM_PX = 80;

function Messages({ messages }: { messages: readonly ChatMessage[] }) {
  const box = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const newest = messages.at(-1);

  // Jump to the newest message when the chat opens, when you send one, and when one
  // arrives while you're at the bottom. If you've scrolled up to read, it stays put.
  // Only the list scrolls, so the header and the message box stay where they are.
  useEffect(() => {
    const el = box.current;
    if (el && (atBottom.current || newest?.mine)) el.scrollTop = el.scrollHeight;
  }, [newest?.id, newest?.mine]);

  const onScroll = () => {
    const el = box.current;
    if (el) atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX;
  };

  if (messages.length === 0) {
    return <p className="mt-10 flex-1 text-center text-ink-soft">No messages yet. Say hi to the group.</p>;
  }
  return (
    <div
      ref={box}
      onScroll={onScroll}
      data-testid="chat-scroll"
      className="mt-6 max-h-[55dvh] min-h-0 flex-1 overflow-y-auto overscroll-contain pr-1 md:max-h-none"
    >
      <ol aria-label="Messages" aria-live="polite" className="space-y-4 pb-2">
        {messages.map((m) => (
          <MessageItem key={m.id} message={m} />
        ))}
      </ol>
    </div>
  );
}

function MessageItem({ message: m }: { message: ChatMessage }) {
  const time = formatSentAt(m.sentAt);
  if (m.kind === "system") {
    return (
      <li className="flex justify-center">
        <span className="rounded-md bg-surface-muted px-3 py-1.5 text-center text-sm font-semibold text-ink-soft">
          {m.body} · {time}
        </span>
      </li>
    );
  }
  if (m.mine) {
    return (
      <li className="flex flex-col items-end">
        <p className="text-sm text-ink-soft">
          <span className="font-semibold text-ink">You</span> · {time}
        </p>
        <p className="mt-1 max-w-[85%] rounded-lg bg-brand px-4 py-2.5 break-words whitespace-pre-wrap text-white">{m.body}</p>
      </li>
    );
  }
  const name = m.senderName ?? "Someone";
  return (
    <li className="flex items-end gap-3">
      <Avatar name={name} size="sm" tone={m.senderRole === "driver" ? "dark" : "light"} />
      <div className="min-w-0 max-w-[85%]">
        <p className="text-sm text-ink-soft">
          <span className="font-bold text-ink">{name}</span>
          {m.senderRole === "driver" && " · driver"} · {time}
        </p>
        <p className="mt-1 rounded-lg bg-surface-muted px-4 py-2.5 break-words whitespace-pre-wrap">{m.body}</p>
      </div>
    </li>
  );
}

function Composer({ tripId, role }: { tripId: string; role: "driver" | "rider" | undefined }) {
  const send = useSendMessage(tripId);
  const [text, setText] = useState("");
  const trimmed = text.trim();
  const phone = looksLikePhoneNumber(trimmed);
  const tooLong = trimmed.length > MAX_MESSAGE_LENGTH;
  const hint = phone
    ? "Phone numbers aren't shared in GetDrove. Use the chat to coordinate instead."
    : tooLong
      ? `That's ${trimmed.length} characters; messages can be up to ${MAX_MESSAGE_LENGTH}.`
      : undefined;

  const post = (body: string) => {
    if (!body || send.isPending) return;
    send.mutate(body, { onSuccess: () => setText((current) => (current.trim() === body ? "" : current)) });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!hint) post(trimmed);
  };

  return (
    <div className="mt-4 shrink-0 space-y-3 border-t-2 border-line pt-4">
      <div className="flex flex-wrap gap-2">
        {quickReplies(role).map((reply) => (
          <button
            key={reply}
            type="button"
            disabled={send.isPending}
            onClick={() => post(reply)}
            className="rounded-full border-2 border-line-strong px-4 py-2 font-semibold hover:bg-surface-muted disabled:opacity-50"
          >
            {reply}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="flex items-center gap-3">
        <label htmlFor="chat-message" className="sr-only">
          Message the group
        </label>
        <input
          id="chat-message"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Message the group"
          autoComplete="off"
          aria-invalid={Boolean(hint)}
          aria-describedby={hint ? "chat-hint" : undefined}
          className={cn(
            "h-14 min-w-0 flex-1 rounded-full bg-surface-muted px-5 text-base outline-none focus:ring-2 focus:ring-ink",
            hint && "ring-2 ring-danger",
          )}
        />
        <button
          type="submit"
          aria-label="Send"
          aria-busy={send.isPending || undefined}
          disabled={!trimmed || Boolean(hint) || send.isPending}
          className="flex size-14 shrink-0 items-center justify-center rounded-full bg-brand text-white hover:bg-brand-hover disabled:cursor-not-allowed disabled:bg-line disabled:text-subtle"
        >
          {send.isPending ? <Spinner className="size-5" /> : <ArrowUp aria-hidden="true" className="size-6" strokeWidth={2.5} />}
        </button>
      </form>
      {hint && (
        <p id="chat-hint" className="text-sm font-semibold text-danger">
          {hint}
        </p>
      )}
      {send.error && (
        <p role="alert" className="text-sm font-semibold">
          {sendError(send.error.code)}
        </p>
      )}
    </div>
  );
}

function LoadError({ error, onRetry }: { error: ApiError | null; onRetry: () => void }) {
  if (error?.code === "not_a_member") {
    return (
      <Message title="This chat is for the trip's members">
        <p>Only the driver and the riders they accepted can read and post here.</p>
        <Link href="/trips" className={buttonStyles({ size: "md", fullWidth: true })}>
          My trips
        </Link>
      </Message>
    );
  }
  if (error?.code === "chat_not_found") {
    return (
      <Message title="No chat yet">
        <p>The chat opens once the driver accepts a rider.</p>
        <Link href="/trips" className={buttonStyles({ size: "md", fullWidth: true })}>
          My trips
        </Link>
      </Message>
    );
  }
  return (
    <Message title="We couldn't load the chat">
      <p>{error?.message}</p>
      <Button size="md" fullWidth onClick={onRetry}>
        Try again
      </Button>
    </Message>
  );
}

function Message({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="alert" className="mt-8 space-y-4 text-ink-soft">
      <h2 className="text-2xl leading-tight text-ink">{title}</h2>
      {children}
    </div>
  );
}
