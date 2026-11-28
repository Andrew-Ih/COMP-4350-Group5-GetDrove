"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { getMessages, getRoute, sendMessage } from "../api/chatApi";
import { CHAT_PAGE_SIZE, CHAT_POLL_MS, type ChatMessage, type ChatPage, lastId, mergeMessages } from "../model/chat";

const chatKey = (tripId: string) => ["chat", tripId] as const;

/**
 * The trip's chat. The first load gets every message; after that it asks every few
 * seconds for only the ones after the newest, and adds them. It stops when the chat is
 * closed (the trip ended) and when the page is left: with nothing watching the query,
 * React Query stops polling.
 */
export function useChat(tripId: string) {
  const queryClient = useQueryClient();
  return useQuery<ChatPage, ApiError>({
    queryKey: chatKey(tripId),
    queryFn: async () => {
      const shown = queryClient.getQueryData<ChatPage>(chatKey(tripId));
      let after = shown ? lastId(shown.messages) : undefined;
      let messages = shown?.messages ?? [];
      // A full page means there may be more: keep asking until there aren't.
      for (;;) {
        const page = await getMessages(tripId, after);
        messages = mergeMessages(messages, page.messages);
        if (page.messages.length < CHAT_PAGE_SIZE) return { ...page, messages };
        after = lastId(messages);
      }
    },
    retry: retryServerErrors,
    refetchInterval: (query) => (query.state.data?.closed || query.state.error ? false : CHAT_POLL_MS),
  });
}

/** Sends a message and shows it straight away. A refusal fetches the chat again (it may have closed). */
export function useSendMessage(tripId: string) {
  const queryClient = useQueryClient();
  return useMutation<ChatMessage, ApiError, string>({
    mutationFn: (body) => sendMessage(tripId, body),
    onSuccess: (sent) =>
      queryClient.setQueryData<ChatPage>(chatKey(tripId), (page) => (page ? { ...page, messages: mergeMessages(page.messages, [sent]) } : page)),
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
