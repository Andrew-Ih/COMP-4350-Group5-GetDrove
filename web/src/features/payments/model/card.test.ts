import { describe, expect, it } from "vitest";

import {
  brandName,
  cardErrorMessage,
  cardExpiry,
  cardLabel,
  defaultCard,
  notRemovedNote,
  type PaymentMethod,
  quietRemoveFailure,
  safeNext,
} from "./card";

const visa: PaymentMethod = { id: "pm_1", brand: "visa", last4: "4242", expMonth: 3, expYear: 2030, isDefault: true };

describe("the saved card", () => {
  it("is described by brand, last 4 digits and expiry", () => {
    expect(cardLabel(visa)).toBe("Visa ending in 4242");
    expect(cardExpiry(visa)).toBe("Expires 03/30");
    expect(brandName("mastercard")).toBe("Mastercard");
    expect(brandName("something_new")).toBe("Card");
  });

  it("is the default card, or the first", () => {
    const other = { ...visa, id: "pm_2", isDefault: false };
    expect(defaultCard([other, visa])).toBe(visa);
    expect(defaultCard([other])).toBe(other);
    expect(defaultCard([])).toBeUndefined();
  });
});

describe("replaced cards that couldn't be removed (#501)", () => {
  it("says nothing for a card still held for a ride, or already gone", () => {
    expect(quietRemoveFailure("card_in_use")).toBe(true);
    expect(quietRemoveFailure("card_not_found")).toBe(true);
    expect(quietRemoveFailure("payments_unavailable")).toBe(false);
    expect(quietRemoveFailure("unexpected_error")).toBe(false);
  });

  it("names the cards left behind", () => {
    const mastercard = { ...visa, id: "pm_2", brand: "mastercard", last4: "4444" };
    expect(notRemovedNote([visa])).toBe(
      "We couldn't remove your old card, Visa ending in 4242. We'll try again the next time you open this page.",
    );
    expect(notRemovedNote([visa, mastercard])).toMatch(/^We couldn't remove your old cards, Visa ending in 4242, Mastercard ending in 4444\./);
  });
});

describe("cardErrorMessage", () => {
  it("explains declined and invalid cards", () => {
    expect(cardErrorMessage({ code: "card_declined", declineCode: "generic_decline" })).toBe("Your card was declined. Try a different card.");
    expect(cardErrorMessage({ code: "card_declined", declineCode: "insufficient_funds" })).toMatch(/insufficient funds/);
    expect(cardErrorMessage({ code: "expired_card" })).toMatch(/expired/);
    expect(cardErrorMessage({ code: "incorrect_cvc" })).toMatch(/CVC/);
  });

  it("falls back to Stripe's own message, then a general one", () => {
    expect(cardErrorMessage({ code: "something_else", message: "Stripe says no." })).toBe("Stripe says no.");
    expect(cardErrorMessage({})).toBe("We couldn't save this card. Try again.");
  });
});

describe("safeNext", () => {
  it("allows a page on this site", () => {
    expect(safeNext("/ride/trip/t1?lat=1&lng=2")).toBe("/ride/trip/t1?lat=1&lng=2");
  });

  it("refuses anything that could leave the site", () => {
    expect(safeNext("https://example.com")).toBeUndefined();
    expect(safeNext("//example.com")).toBeUndefined();
    expect(safeNext(undefined)).toBeUndefined();
  });
});
