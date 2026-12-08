# Feedback close-out

The feedback we received during the project, what we changed because of it, and where the change is. Every issue labelled `feedback` on the board is listed here.

| Feedback | From | What we did | Status |
|---|---|---|---|
| Live driver tracking was too risky for core scope | Instructor, on the proposal | Moved to the stretch goals ([ADR 0018](../architecture/adr/0018-live-tracking-as-stretch-goal.md)) | Done in Sprint 1 |
| After verifying their email, the student isn't logged in and the page doesn't move on ([#474](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/474)) | Instructor, Sprint 2 check-in | Verifying now logs you in, and the tab you signed up in moves on by itself ([ADR 0028](../architecture/adr/0028-verifying-logs-you-in.md), [#483](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/483), [#502](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/502)) | Released in v0.3.0 |
| The verification email takes too long; we thought it hadn't sent ([#472](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/472)) | Group 4, cross-team testing | Found and fixed the cause (below, [#511](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/511)) | Released in v0.3.0 |
| The address search bar is in a confusing place relative to the pickup area; put it in the pickup section, like Google Maps or Apple Maps ([#472](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/472)) | Group 4, cross-team testing | You now type the address in the pickup row itself ([#513](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/513)) | Released in v0.3.0 |

## The verification email (#472)

**What we found.** UofM email runs on Microsoft 365, which opens every link in an incoming email to check it before the student sees the email. Our `/verify` page verified the account as soon as it loaded, so Microsoft's check used up the one-time link. By the time the student clicked it, the link had already been used, and they saw "This link doesn't work". So from the student's side, the email seemed slow or broken, even though their account had been verified.

**What we changed.** `/verify` now shows a **Verify my email** button, and the link is only used when the student presses it. Link checkers open pages but don't press buttons. This was released in v0.3.0 ([#511](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/511)).

**How we checked it.** A new test opens the page and checks nothing is sent until the button is pressed. We also signed up with real `@myumanitoba.ca` addresses on the live site: the email came through quickly, and the link worked on the first click.

## The address search (#472)

**Before:** the "Or type an address" bar sat on its own between the form and the time, separate from the pickup area it sets, so it wasn't clear what it was for.

**Now:** like Google Maps or Apple Maps, you type the address in the area row itself: the pickup area going to campus, the drop-off area coming home, or the starting area when posting a trip. Typing an address, "Use my location" and tapping the map are all in that one row, and the separate search bar is gone ([#513](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/513)). The typed address is still only used for the search, never saved.
