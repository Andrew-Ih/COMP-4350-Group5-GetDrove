# Git Workflow

> Part of the [team process docs](../../CONTRIBUTING.md). Back to [README](../../README.md).

We use **short-lived task branches straight from `develop`**, plus release and hotfix branches for `main`. Nobody pushes directly to `main` or `develop`; every change reaches them through a pull request.

We used a feature branch per user story until Sprint 2. Stories that ran for a week fell behind `develop`, needed repeated sync pull requests, and held back work that other stories depended on, so from Sprint 3 every task goes straight into `develop` ([Sprint 2 retro](../retros/sprint2.md#what-well-change-for-sprint-3), #477).

## Branches

| Branch | Created from | Merged into | Purpose |
|---|---|---|---|
| `main` | — | — | Released, stable code only. **Every merge deploys the live site.** Every commit on `main` is a tagged release. |
| `develop` | `main` (once) | — | Integration branch. Every task comes together here as soon as it's reviewed. Every merge runs the full test suite and publishes deployable images (it does not change the live site). |
| `task/*`, `fix/*`, `docs/*`, etc. | `develop` | `develop` | One branch per task or bug, merged within a few days. A user story is done when all of its tasks are merged; the project board, not a branch, tracks the story. |
| `release/*` | `develop` | `main` **and** `develop` | Preparing a release: final bug fixes, version number, release notes. |
| `hotfix/*` | `main` | `main` **and** `develop` | Urgent fixes to released code that can't wait for the next release. |

`main` is the repository's default branch, so the repository page shows the latest release and the milestone submissions. Day-to-day work still happens on task branches and `develop`, which means:

- **New pull requests target `main` by default.** When you open a pull request from a work branch, change the **base** branch to `develop`. Reviewers should check the base branch too.
- **`Closes #…` only closes the issue automatically when the change reaches `main`** (in the next release). After merging a work branch, close its issue yourself, or leave it to close with the release; the project board moves the card to Done when the pull request is merged either way.

## Branch names

Work branches use the task's issue number:

```
<type>/<issue-number>-<short-description>
```

```
task/156-trip-status-endpoints
fix/57-chat-access-after-removal
docs/477-git-workflow
```

Types: `task`, `fix`, `refactor`, `test`, `docs`, `chore`. Every work branch is created from `develop`. We no longer create `feature/` branches.

Release and hotfix branches use the version number:

```
release/0.3.0
hotfix/0.3.1-seat-count-negative
```

## Versioning

We use [semantic versioning](https://semver.org/) (`MAJOR.MINOR.PATCH`):

- Each release increases the minor version: `v0.1.0`, `v0.2.0`, `v0.3.0`, and so on. A sprint may have more than one release.
- The release that closes each sprint is noted in that sprint's `sprintN.md`.
- A hotfix increases the patch version, e.g. `v0.2.0` → `v0.2.1`.
- Releases before the first sprint release (for example, deploying the walking skeleton) use `v0.0.x`.
- The final submitted version is `v1.0.0`.

## Working on a task (day to day)

Keep each task small enough to review in one sitting and merge within **two or three days**. If a task is growing past that, split it into another task on the board.

1. Start from the latest `develop`:
   ```bash
   git checkout develop && git pull
   git checkout -b task/156-trip-status-endpoints
   ```
2. Make the change, with its tests, and commit:
   ```bash
   git add .
   git commit -m "feat(trips): start, picked-up, no-show and complete endpoints"
   git push -u origin task/156-trip-status-endpoints
   ```
3. Before opening the pull request, bring in what others merged and run the checks:
   ```bash
   git fetch
   git merge origin/develop
   ./scripts/check.sh
   ```
4. Open a pull request **into `develop`** (change the base from the default `main`). It needs one approval and passing checks. If `develop` moves while it's open, the **Update branch** button is fine on pull requests into `develop`.
5. Merge it with **Squash and merge**, so each task is one commit on `develop`. Delete the branch and close the issue (see above).

**Keep `develop` working.** Every task you merge must leave `develop` releasable, because any release takes whatever is there:

- A new screen that isn't finished yet isn't linked from the app's navigation or other pages until its story is done; it can only be reached by typing its URL.
- Backend work that changes behaviour other services rely on starts with its contract (a contract-first pull request), as before.
- If a task can't be finished safely in one piece, split it so that each piece leaves `develop` working.

**When your task depends on someone else's:** wait until theirs is merged into `develop`, then `git merge origin/develop` into your branch. Don't base your branch on another person's task branch.

## Finishing a story

A story is done when every one of its tasks is merged into `develop` and its acceptance criteria are checked off. Whoever merges the last task checks the criteria against `develop` (or the live site after the next release) and closes the story. There's no story branch or story pull request to merge.

## Making a release

Releases are prepared and merged by the **GitHub Manager (Andrew)**, as set out in the [working agreement](working-agreement.md). `main` only ever receives tested release or hotfix branches, and **merging into `main` deploys the live site** (see [Deployment](#deployment-and-branches)).

**When to release:** at the end of every sprint at minimum, so the milestone submission is live. Release more often whenever a useful set of stories is finished on `develop`, and always before a demo meeting, so the live site shows current work.

1. Create the release branch from `develop`:
   ```bash
   git checkout develop && git pull
   git checkout -b release/0.2.0
   git push -u origin release/0.2.0
   ```
2. On the release branch, only bug fixes, version-number updates, and release notes are allowed. No new features; those wait for the next release. Task work into `develop` continues as normal.
3. Open a pull request from `release/0.2.0` into `main`. After approval, merge it with **Create a merge commit**. This starts the deployment to the live site; check that the workflow and its smoke test pass.
4. Tag the release on `main` and push the tag:
   ```bash
   git checkout main && git pull
   git tag -a v0.2.0 -m "Release 0.2.0"
   git push origin v0.2.0
   ```
   Pushing the tag also publishes the release's images to DockerHub ([Release images](../deployment/deployment.md#release-images-on-dockerhub)); check that its run is green.
   Then create a GitHub Release from the tag with a short summary of what's included.
   If this release is a sprint submission, also tag it as described in [Milestone submission tags](#milestone-submission-tags).
5. Bring `main` back into `develop`, so `develop` has the release's merge commit and any fixes made during the release. Do this **after every release, even when nothing was fixed on the release branch**; otherwise the next release pull request is "behind" `main`, and clicking **Update branch** on it makes the deploy rebuild every image instead of reusing `develop`'s:
   ```bash
   git checkout develop && git pull
   git checkout -b sync/main-into-develop-0.2.0
   git merge origin/main --no-edit
   git push -u origin sync/main-into-develop-0.2.0
   ```
   Open a pull request into `develop` and merge it with **Create a merge commit**.
6. Delete the release branch. **Never click Update branch on a release pull request into `main`.**

## Milestone submission tags

Each sprint submission is marked with a tag on `main`, named `sprint-0`, `sprint-1`, `sprint-2`, and so on. Files like `README.md` and the docs keep changing in later sprints, so the tag is how the marker (and we) can see exactly what was submitted for each milestone.

- The tag points at the commit on `main` that was submitted. For sprints with a release, that is the release's merge commit, so it carries both tags (for example `v0.2.0` and `sprint-1`).
- The GitHub Manager creates it through **Releases → Draft a new release**: type the new tag name (`sprint-N`), set the target to `main`, title it `Sprint N: <short summary>`, and list what was submitted. Or from the command line:
  ```bash
  git checkout main && git pull
  git tag -a sprint-1 -m "Sprint 1 submission"
  git push origin sprint-1
  ```
- Tags are never moved or deleted once the submission deadline has passed. If something has to change after submission, it goes in the next release.
- `sprintN.md` links to its tag, e.g. `https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/tree/sprint-1`.

`sprint-0` marks the Sprint 0 planning submission.

## Hotfixes

Used only for serious problems in released code (for example, something broken in a version we're demoing).

1. Create the branch from `main`:
   ```bash
   git checkout main && git pull
   git checkout -b hotfix/0.2.1-seat-count-negative
   ```
2. Fix the problem and open a pull request into `main`. After approval, merge with **Create a merge commit**, which deploys the fix to the live site.
3. Tag the new version (`v0.2.1`) on `main` as in the release steps.
4. Open a pull request from the hotfix branch into `develop` so the fix isn't lost, then merge it.
5. Delete the hotfix branch.

If a release branch is open at the time, merge the hotfix into the release branch instead of `develop`; it reaches `develop` when the release is merged back.

## Deployment and branches

We run **one live environment**, and it tracks **`main`** ([ADR 0016](../architecture/adr/0016-google-cloud-hosting-and-deploy-from-main.md)):

```
task branches ──PR──▶ develop ──▶ CI + build images (tagged by commit) ──▶ GitHub Container Registry
                         │
                   release branch
                         │
                         ▼
                       main ──▶ deploy to the live site + smoke test
                         │
                    tag vX.Y.Z ──▶ versioned images on DockerHub (planned for Sprint 3, #189)
```

- **`develop` (continuous delivery):** every merge runs the full test suite and builds and publishes deployable images. Nothing reaches the live site yet.
- **`main` (continuous deployment):** every merge (a release or hotfix) deploys to the live site automatically and runs a smoke test. A failed smoke test marks the workflow red and alerts the team in Discord.
- **The live site always matches a release on `main`**, so the instructor only ever sees reviewed, released code.
- **Rolling back:** if a release breaks the live site, redeploy the previous release tag's images, then fix with a hotfix.
- **Hotfixes** are merged into `main` (which deploys them) and then into `develop`.
- **`main` is the default branch**, but day-to-day work happens on task branches and `develop`. Each sprint's submission is released to `main` and tagged `sprint-N`, so both branches match at every milestone.

## Commit messages

We follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<area>): <what changed, in the present tense>
```

Examples:

```
feat(routing): store computed route when a trip is posted
fix(requests): prevent seat count from going below zero
test(requests): simulate concurrent requests for the last seat
```

Keep commits focused on one change. Don't commit commented-out code, debugging output, or generated files.
