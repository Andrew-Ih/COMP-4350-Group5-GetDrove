import { paymentsApi, unwrap } from "@/shared/api";

/** POST /api/payments/setup-intent: starts adding a card; its clientSecret goes to Stripe. */
export function createSetupIntent() {
  return unwrap(paymentsApi.POST("/setup-intent"));
}

/**
 * DELETE /api/payments/methods/{id}: removes the card from the student's Stripe account
 * (#464). Refused with 409 card_in_use while a ride still needs it.
 */
export function removeCard(cardId: string) {
  return unwrap(paymentsApi.DELETE("/methods/{payment_method_id}", { params: { path: { payment_method_id: cardId } } }));
}

/** GET /api/payments/methods: the student's saved cards (brand, last 4, expiry), read from Stripe. */
export function getPaymentMethods() {
  return unwrap(paymentsApi.GET("/methods"));
}
