# ADR 0028: Verifying your email logs you in

- **Status:** Proposed
- **Date:** 2026-11-18

## Context

After signing up, a student gets an email with a link to verify their address (#5). Until now, opening the link verified the account and then showed "You're verified. Log in", and the tab where they signed up kept saying "Check your email". So a new student had to type their password again straight after proving who they are, in a tab they hadn't started in. Our instructor pointed this out in the Sprint 2 check-in: after verifying, the student should simply be logged in, and the page they signed up on should move on by itself (#474).

Logging in normally gives an access token and sets the `refresh_token` cookie ([ADR 0022](0022-login-sessions.md)).

## Options considered

- **Keep it as it is:** safe, but it's the friction the instructor flagged.
- **The signup tab logs in by itself:** it keeps the password in memory and retries `POST /auth/login` every few seconds until the email is verified. No backend change, and it works when the email is opened on another device, but the password stays in the page longer, and each retry costs the server a password hash.
- **Verifying logs you in:** `POST /auth/verify` returns a session exactly as `/auth/login` does. The link works once, for 24 hours, and only ever goes to the student's own UofM inbox, so using it proves who they are as well as their password does. This is what most sites do.

## Decision

**`POST /auth/verify` logs the student in.** On success it answers **200** with the same body as `/auth/login` (`accessToken`, `tokenType`, `expiresIn`) and sets the same `refresh_token` cookie, instead of **204** with no body. Its errors are unchanged (`400 invalid_token`, `410 token_expired`, `422 invalid_input`), and an error never sets a cookie. A link whose account was deleted is `invalid_token`.

In the web app:

- The verify page starts the session and goes straight to the rider home.
- It tells the app's other tabs on the session channel the login already uses for logging out. The "Check your email" tab hears it, picks up the session from the shared cookie, and goes to the rider home too. It also checks for a session when the student comes back to it, in case the browser has no channel.
- If the email is opened on another device (a phone), that device is logged in. The original tab offers "Log in" for when the student comes back to it.

## Consequences

**Positive**

- A new student goes from the email straight into the app, in both tabs.
- No password is kept in the page, and no extra requests are made while waiting.

**Negative / trade-offs**

- Anyone who gets hold of an unused verification link can log in as that student, once, within 24 hours. Before, they could only verify the address. The link is single-use, expires, is replaced by "send it again", and is only sent to the student's own inbox, which is the same trust a "forgot password" link would rely on.
- A contract change: `/auth/verify` answers 200 instead of 204. The web app is its only consumer and changes with it.
