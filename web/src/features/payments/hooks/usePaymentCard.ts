"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { ApiError } from "@/shared/api";

import { getPaymentMethods, removeCard } from "../api/paymentsApi";
import type { PaymentMethod } from "../model/card";

const methodsKey = ["payments", "methods"] as const;

/** The student's saved cards. */
export function usePaymentMethods() {
  return useQuery<PaymentMethod[], ApiError>({ queryKey: methodsKey, queryFn: getPaymentMethods });
}

/** Removes one card (#501), then reads the cards again, whatever the answer. */
export function useRemoveCard() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: async (cardId) => {
      await removeCard(cardId);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: methodsKey }),
  });
}
