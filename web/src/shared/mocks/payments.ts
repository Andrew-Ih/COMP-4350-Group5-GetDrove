import { http, HttpResponse } from "msw";

import type { components as Payments } from "@/shared/api/generated/payments";

/**
 * Mock API for payment cards (#152), matching the Payments contract. There's no Stripe
 * account in mock mode: the stand-in card form (features/payments/ui/MockCardField) adds
 * the card here, the way Stripe would, and GET /api/payments/methods lists it. The student
 * starts with no card.
 *
 * Removing a card (#501): DELETE /api/payments/methods/{id} removes it, and the newest
 * left becomes the default. A card ending in 1881 (Visa 4012 8888 8888 1881) acts as one
 * an upcoming ride still needs: 409 card_in_use.
 */

type PaymentMethod = Payments["schemas"]["PaymentMethod"];

const cards: PaymentMethod[] = [];

/** What a successful stripe.confirmCardSetup does: the card is now on the student's account. */
export function addMockCard(card: { brand: string; last4: string }) {
  for (const c of cards) c.isDefault = false; // the newest card is the one holds go on
  cards.unshift({ id: `pm_mock_${cards.length + 1}`, brand: card.brand, last4: card.last4, expMonth: 12, expYear: 2030, isDefault: true });
}

/** Removes the saved cards (for tests). */
export function resetMockCards() {
  cards.length = 0;
}

/** The card ending in this pretends to be held for an upcoming ride. */
export const IN_USE_LAST4 = "1881";

function problem(status: number, code: string, detail: string, instance: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, detail, instance, code, requestId: "mock" },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

export const paymentHandlers = [
  http.post("*/api/payments/setup-intent", () =>
    HttpResponse.json({ clientSecret: "seti_mock_secret" } satisfies Payments["schemas"]["SetupIntent"], { status: 201 }),
  ),
  http.get("*/api/payments/methods", () => HttpResponse.json(cards)),
  http.delete("*/api/payments/methods/:cardId", ({ params }) => {
    const instance = `/methods/${String(params.cardId)}`;
    const index = cards.findIndex((c) => c.id === params.cardId);
    if (index === -1) return problem(404, "card_not_found", "No card with this ID on your account", instance);
    if (cards[index]!.last4 === IN_USE_LAST4) {
      return problem(409, "card_in_use", "You have an upcoming accepted ride; add a new card to replace this one instead", instance);
    }
    cards.splice(index, 1);
    if (cards.length > 0 && !cards.some((c) => c.isDefault)) cards[0]!.isDefault = true; // newest first
    return new HttpResponse(null, { status: 204 });
  }),
];
