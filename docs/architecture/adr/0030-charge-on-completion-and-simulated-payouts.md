# ADR 0030: Charge the held share when the trip completes; pay drivers out weekly, simulated

- **Status:** Accepted
- **Date:** 2026-11-29

## Context

A rider's share is held on their card when they're accepted ([ADR 0025](0025-payment-holds.md)). Story #67 says riders are charged only after the trip happens, and a no-show is charged under the cancellation policy ([ADR 0012](0012-pricing-and-no-shows.md)). Drivers need to see what they've earned and when it's paid (#73). Paying real money to students needs Stripe Connect, with identity checks and bank details for every driver.

## Options considered

- **Capture when the driver completes the trip (chosen):** Payments reacts to `TripCompleted` and captures each picked-up rider's hold; a no-show is charged from `RiderNoShow`.
- **Capture on pickup:** earlier, but a trip that's abandoned after pickup would already be charged.
- **Real payouts with Stripe Connect:** what a real product needs, but onboarding every driver (identity, bank account) is out of scope for a course project and a test-mode Stripe account.
- **No payouts at all:** drivers would only see a total, with no idea when they'd be paid.

## Decision

- When the trip completes, Payments captures the saved hold for each rider marked **picked up**, for exactly the quoted amount, with a Stripe idempotency key per request, and publishes `PaymentCaptured`. A rider marked a **no-show** is charged their quoted share times the configured no-show percentage (100%).
- Payments records an **earnings entry** for the driver from each `PaymentCaptured`. Entries are **paid out by a weekly settlement** on the Monday after the week they were earned in (Winnipeg time). The payout is **simulated**: entries are marked paid, and no money is sent.

## Consequences

**Positive**

- Riders are only charged for rides that happened, and the charge can't happen twice.
- Earnings, the weekly chart and the payout date come from one ledger, built from events.
- Swapping in real payouts later only changes the settlement step.

**Negative / trade-offs**

- Payouts are simulated, a documented limitation.
- If the driver never completes a trip, its holds stay until they're released or expire; completing is on the driver.
