# Measuring the opening

**Objective:** Tek5 Objective 1, "Measure the opening": repository traffic, outsiders who interacted, contributions received.

GitHub keeps traffic for 14 days only, so each snapshot is written here with its date. Take a new one before each mentor session and before the defence, and add it below the last one; never edit an old snapshot.

## How the numbers are taken

From the GitHub API, with a maintainer's token (traffic needs push access):

```sh
gh api repos/Horus-EIP/<repo>/traffic/views
gh api repos/Horus-EIP/<repo>/traffic/clones
gh api repos/Horus-EIP/<repo>/traffic/popular/referrers
gh api repos/Horus-EIP/<repo>/forks
gh api "repos/Horus-EIP/<repo>/issues?state=all&per_page=100"
gh api "repos/Horus-EIP/<repo>/issues/comments?per_page=100"
```

The same numbers are on GitHub under Insights, Traffic.

How to read them:

- A **view** is a page load on github.com; **unique** counts distinct visitors. The three maintainers' own visits are included, and GitHub gives no way to remove them.
- A **clone** includes every CI run, because each job checks the repository out. On `horus` most clones are CI, not people.
- An **outsider** is anyone who is not one of the three maintainers and not a bot.

## Snapshot of 03/12/2026 (traffic from 19/11/2026 to 02/12/2026)

| | `horus-bench-kit` (public, Apache-2.0) | `horus` (private) |
|---|---|---|
| Views (unique visitors) | 103 (8) | 443 (4) |
| Clones (unique cloners) | 133 (45) | 1,080 (91), mostly CI |
| Referrers | github.com: 1 view, 4 unique | github.com: 1 view, 2 unique |
| Stars, forks, watchers | 0, 1, 0 | 0, 0, 0 |
| Most viewed pages | the home page, issues, issue #4, pull requests #5 and #6, the `examples/` folder | pull requests, the home page, issues, Actions |

### Outsiders who interacted

| Who | Where | What |
|---|---|---|
| @grovlet | `horus-bench-kit` | Commented on issue #4 (13/10/2026), forked the kit (22/11/2026) and sent pull request #6, merged 24/11/2026 ([CONTRIBUTORS.md](../../CONTRIBUTORS.md#external-contributors)) |

Two outsiders have signed the Contributor Agreement and are members of the `signed-contributors` team of the Horus-EIP organisation (@grovlet and one more). The second has no issue, comment or pull request yet.

### Contributions received

| Contribution | Repository | Outcome |
|---|---|---|
| [horus-bench-kit#6](https://github.com/Horus-EIP/horus-bench-kit/pull/6), "Eval: detect truncation and support reasoning models", by @grovlet | `horus-bench-kit` | Merged 24/11/2026, after two approvals; the review is on the pull request |

### Testers

Testers outside the team install Horus from the release ZIP on [horus.lothmar.com](https://horus.lothmar.com/download/latest), not from GitHub, so they do not show in the traffic above. The acceptance-test evaluations they sent back are counted in the ATP feedback, not here.

### What the numbers say

The kit is found mostly through links we post, not through GitHub search: one referrer, no stars. Its pages that get read are the issues and the pull requests, which is where a contributor starts. `horus` being private, its views are the three maintainers and the invited contributors.
