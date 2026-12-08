# Sprint 3 retro

> Back to [Sprint 3](../../sprint3.md) · Previous: [Sprint 2 retro](sprint2.md) · Feedback: [close-out](feedback.md)

**Reviewed by:** the whole team, December 8, 2026

## Did we do what we said in Sprint 2?

The Sprint 2 retro ended with three changes, each with a check.

| Change we agreed | Check | What happened | Keep? |
|---|---|---|---|
| **Short-lived task branches from `develop`** ([#477](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/477)) | No `sync/*` pull requests, and task branches merged within three days | **Done.** 62 pull requests merged into `develop`, with a median of under 2 hours from opening to merging and 90% within about a day. The only sync pull requests were the two that bring a release back from `main` (#470, #516), which the workflow expects. No more feature branches drifting for a week. | Yes |
| **Release early, and test each release as a newcomer** | At least three releases, none in the last 24 hours | **Missed.** One release mid-sprint (v0.3.0, December 3) and the final one (v1.0.0, December 8). The trip-day, payment and safety stories depended on each other and landed late, so there was little worth releasing earlier. | Yes, with smaller stories (below) |
| **An end-to-end browser test of the booking flow** ([#435](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/435)) | It runs in the Deploy workflow | **Partly.** It runs on every pull request instead, which catches breaks earlier, but against the web app in mock mode rather than the real services, which we judged too slow and fiddly to set up in CI in the last week. | Yes |

## What we're proud of

- **A trip that really happens, end to end.** Start, pick up, no-show and complete drive everything after them through events: the charge, earnings, the rating prompt, the no-show count, the end of chat and of share links. None of those services calls Trips to ask; they react to what it publishes.
- **Contract-first, across the whole sprint.** One reviewed pull request settled the contracts for ratings, safety and sharing ([#522](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/522)) before any of it was built, so the screens were built against the mock API in parallel and met the backend with little to fix.
- **Measuring instead of guessing.** The load test said search was the bottleneck, profiling said why (calls between services, not the database), and the fix doubled throughput. Trivy found vulnerabilities in packages we'd never chosen, and we fixed every one in our own images by updating packages and removing tools they never use.
- **Reviews that caught real problems before merge:** a migration that would have stopped Accounts from starting, an edge case sweep whose hand-written cases never ran, a dependency update that would have downgraded four packages, and a commit that would have added 100,000 lines of local files.

## What could have been better

- **Everything landed at the end.** 27 of the sprint's 62 pull requests merged in the last two days. Reviews were rushed, the last two stories ([#134](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/134), [#171](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/171)) went through review on the final days, and the docs were written at the end.
- **Stories were too big to release on their own.** Trip execution, capture, earnings and ratings were separate stories but useless without each other, which is why we released once mid-sprint instead of weekly.
- **Merge order between dependent pull requests** still caused rework: two migrations written against the same parent, and branches that needed updating after every merge.

## How testing fit into our workflow

Every pull request ran the whole suite, and nothing red was merged. New this sprint: the browser flows on every pull request, the edge case sweep before the release, and the weekly Stripe sandbox run. The sweep and the startup tests each found a bug that every unit test had passed over. See [testing status](../../sprint3.md#testing-status).

## If we continued

1. **Smaller stories that can ship alone**, and a release every week, so the last days are for polish, not merging.
2. **Agree the merge order** of dependent pull requests in planning, especially migrations.
3. **Run the browser flows against the real stack** on releases, and take the held-back major updates.
