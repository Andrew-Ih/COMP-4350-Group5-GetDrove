import type { components } from "@/shared/api/generated/payments";

export type PaymentMethod = components["schemas"]["PaymentMethod"];

/** An error from Stripe when confirming the card (its code, decline code and message). */
export type CardError = { code?: string; declineCode?: string; message?: string };

/** "Visa", "Mastercard"… from Stripe's brand name. */
export function brandName(brand: string): string {
  const names: Record<string, string> = {
    visa: "Visa",
    mastercard: "Mastercard",
    amex: "American Express",
    discover: "Discover",
    unionpay: "UnionPay",
    jcb: "JCB",
    diners: "Diners Club",
  };
  return names[brand] ?? "Card";
}

/** "Visa ending in 4242". */
export function cardLabel(card: PaymentMethod): string {
  return `${brandName(card.brand)} ending in ${card.last4}`;
}

/** "Expires 12/30". */
export function cardExpiry(card: PaymentMethod): string {
  return `Expires ${String(card.expMonth).padStart(2, "0")}/${String(card.expYear).slice(-2)}`;
}

/** The card holds go on: the default one, or the first. */
export function defaultCard(cards: PaymentMethod[]): PaymentMethod | undefined {
  return cards.find((c) => c.isDefault) ?? cards[0];
}

/** The cards a newly added one replaces: every card but the default (the newest). */
export function replacedCards(cards: PaymentMethod[]): PaymentMethod[] {
  const current = defaultCard(cards);
  return cards.filter((c) => c.id !== current?.id);
}

/**
 * What the student is told when removing a card fails (#501). Undefined for a card that
 * was already removed (in another tab, say): the list is read again and that's that.
 */
export function removeCardError(code: string): string | undefined {
  switch (code) {
    case "card_not_found":
      return undefined;
    case "card_in_use":
      return "You have an upcoming ride, so this card can't be removed. Add a new card to replace it.";
    case "payments_unavailable":
      return "We couldn't reach our payment provider. Try again.";
    default:
      return "We couldn't remove your card. Try again.";
  }
}

/**
 * Whether a failed removal of a replaced card is expected, so nothing is said: the card
 * still has a payment held on it (it's removed once that ride is charged or released, the
 * next time the card page is opened), or it's already gone.
 */
export function quietRemoveFailure(code: string): boolean {
  return code === "card_in_use" || code === "card_not_found";
}

/** "We couldn't remove your old card, Visa ending in 4242. …" for cards left after a replacement. */
export function notRemovedNote(cards: PaymentMethod[]): string {
  const labels = cards.map(cardLabel).join(", ");
  const which = cards.length === 1 ? "your old card" : "your old cards";
  return `We couldn't remove ${which}, ${labels}. We'll try again the next time you open this page.`;
}

/** What the student is told when Stripe refuses the card. */
export function cardErrorMessage(error: CardError): string {
  switch (error.code) {
    case "card_declined":
      return error.declineCode === "insufficient_funds"
        ? "Your card has insufficient funds. Try a different card."
        : "Your card was declined. Try a different card.";
    case "expired_card":
      return "This card has expired. Try a different card.";
    case "incorrect_cvc":
    case "invalid_cvc":
      return "The security code (CVC) is incorrect.";
    case "incorrect_number":
    case "invalid_number":
      return "The card number is incorrect.";
    case "processing_error":
      return "Your card couldn't be processed. Try again.";
    default:
      return error.message ?? "We couldn't save this card. Try again.";
  }
}

/**
 * Where to go back to after adding a card (`?next=`), only if it's a page on this site:
 * a path starting with one "/", so a link can't send the student somewhere else.
 */
export function safeNext(next: string | undefined): string | undefined {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : undefined;
}
