# Evaluation record

## Status

**Designed, not yet run. No accuracy, quality, cost, or latency scores are claimed.** The repository contains 20 test specifications for each task in `evaluations/`. Run them against the live services, record raw outputs, and complete the tables below before submission.

## Test coverage

| Task | Cases | Coverage |
|---|---:|---|
| Knowledge Brain | 20 | grounded answers, citations, screenshot evidence, abstention, removals, retries, expert memory, API |
| Inbox Agent | 20 | request categories, tone, knowledge lookup, human review, feedback, unchanged streak, revocation |
| Meeting to Scope | 20 | extraction, evidence offsets, long transcripts, feasibility, estimates, baseline changes, approval |

## Model comparison — required before submission

Run at least 20–30 identical representative cases for each candidate model. Keep prompts, temperature, context and test inputs constant. Select two Claude models available to your Anthropic account. Do not compare different test sets.

| Task / decision | Model A | Model B | Cases per model | Quality metric | Median latency | Input/output tokens | Cost per case | Winner and reason |
|---|---|---|---:|---|---:|---:|---:|---|
| Knowledge answers | Pending | Pending | 20–30 | citation correctness + groundedness | Pending | Pending | Pending | Pending |
| Email drafts | Pending | Pending | 20–30 | factuality + tone + edit rate | Pending | Pending | Pending | Pending |
| Meeting extraction | Pending | Pending | 20–30 | requirement recall + evidence accuracy | Pending | Pending | Pending | Pending |

Use the actual current provider prices for the account and date. Calculate cost from measured input/output tokens; do not copy example prices from an old document.

## Reliability and safety checks

- Knowledge API timeout or 5xx: downstream app must mark feasibility/knowledge unavailable and avoid unsupported claims.
- Sitemap interruption: rerun safely; previously stored articles remain available.
- Article removal: only a complete successful sitemap reconciliation can mark an article inactive.
- Unsupported question: create an expert escalation.
- Inbox draft edited/rejected: reset category streak and disable autonomy.
- Inbox unchanged approvals: verify that exactly the 20th consecutive unchanged send enables category autonomy.
- Scope change: compare with the approved baseline; do not silently treat an unapproved draft as a commitment.
- Proposal approval: verify no external send occurs before approval.

## Results to fill after execution

| Measurement | Actual result | Evidence / command |
|---|---|---|
| Task 1 passed / 20 | Not run | `evaluations/task1-knowledge-brain.json` |
| Task 2 passed / 20 | Not run | `evaluations/task2-inbox-agent.json` |
| Task 3 passed / 20 | Not run | `evaluations/task3-meeting-to-scope.json` |
| Mean / median latency | Not measured | Add run logs |
| Cost per task | Not measured | Provider token usage × current rates |
| Retry / abstention / escalation behavior | Not measured | Add run logs |

A case is a pass only when the output is checked against its expected behavior. A successful HTTP response alone is not a quality pass.

## Build-time unit checks

The local build check passed 2 Task 1 unit tests and 3 Task 3 unit tests. Task 2 TypeScript files passed syntax transpilation, but full type checking and runtime tests were not run because npm dependencies could not be downloaded in the build environment. Docker startup, live Claude calls, and the live sitemap crawl were not run. See `VALIDATION.md` for the exact record. These unit checks are not substitutes for the 20-case task evaluations above.
