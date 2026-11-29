"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { getMessages, getRoute, sendMessage } from "../api/chatApi";
import { CHAT_PAGE_SIZE, CHAT_POLL_MS, type ChatMessage, type ChatPage, isFinalChatError, lastId, mergeMessages } from "../model/chat";

const chatKey = (tripId: string) => ["chat", tripId] as const;

/**
 * The chat as shown, plus `cursor`: the newest id the server's list has returned. Polling
 * asks for messages after it, never after a message we just sent: someone else's message
 * can have a lower id than ours without having been fetched yet (#489).
 */
export type ChatState = ChatPage & { cursor: number | undefined };

/**
 * The trip's chat. The first load gets every message; after that it asks every few
 * seconds for only the ones after the newest the server has listed, and adds them. It
 * stops when the chat is closed (the trip ended), when it isn't yours any more
 * (`not_a_member`), and when the page is left: with nothing watching the query, React Query
 * stops polling. A passing failure (offline, a server error) keeps polling.
 */
export function useChat(tripId: string) {
  const queryClient = useQueryClient();
  return useQuery<ChatState, ApiError>({
    queryKey: chatKey(tripId),
    queryFn: async () => {
      const shown = queryClient.getQueryData<ChatState>(chatKey(tripId));
      let after = shown?.cursor;
      let messages = shown?.messages ?? [];
      // A full page means there may be more: keep asking until there aren't.
      for (;;) {
        const page = await getMessages(tripId, after);
        messages = mergeMessages(messages, page.messages);
        after = lastId(page.messages) ?? after;
        if (page.messages.length < CHAT_PAGE_SIZE) return { ...page, messages, cursor: after };
      }
    },
    retry: retryServerErrors,
    refetchInterval: (query) =>
      query.state.data?.closed || isFinalChatError(query.state.error?.code) ? false : CHAT_POLL_MS,
  });
}

/**
 * Sends a message and shows it straight away, without moving the cursor (see ChatState):
 * the next poll still asks from the server's last listed id, and gets ours back once more,
 * which mergeMessages drops. A refusal fetches the chat again (it may have closed).
 */
export function useSendMessage(tripId: string) {
  const queryClient = useQueryClient();
  return useMutation<ChatMessage, ApiError, string>({
    mutationFn: (body) => sendMessage(tripId, body),
    onSuccess: (sent) =>
      queryClient.setQueryData<ChatState>(chatKey(tripId), (page) => (page ? { ...page, messages: mergeMessages(page.messages, [sent]) } : page)),
    onError: () => void queryClient.invalidateQueries({ queryKey: chatKey(tripId) }),
  });
}

/** The trip's route for the map. Shares the cache with the other trip maps. */
export function useChatRoute(tripId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["routing", "route", tripId],
    queryFn: () => getRoute(tripId),
    enabled,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
}
