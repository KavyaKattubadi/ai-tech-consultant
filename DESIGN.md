# Design — AI Tech Consultant

## 1. Business problem

A small software or service company repeats three expensive activities: searching its help centre, answering customer emails, and converting loosely described meetings into scoped work. The solution is one shared source of product truth plus two independent applications. A knowledge update should benefit both applications without copying data or retrieval code.

## 2. Architecture

```mermaid
flowchart TD
  S[Public help-centre sitemap] --> C[Python crawler]
  C --> A[Article and screenshot parser]
  A --> DB[(SQLite article store + FTS index)]
  DB --> K[Knowledge Brain API + Claude]
  K --> E[Expert escalation and approved answer memory]
  K --> I[TypeScript Inbox Agent]
  K --> M[Python Meeting-to-Scope]
  I --> IR[Human review and feedback]
  IR --> IA[20 unchanged drafts gate / autonomy revoke]
  M --> MR[Scope, estimate, proposal]
  MR --> AP[Human approval and audit record]
```

Task 1 is the only component that crawls and retrieves help-centre knowledge. Task 2 and Task 3 call `/ask` over HTTP. This enforces the required service boundary.

## 3. Task 1 — Knowledge Brain

The crawler reads the sitemap, handles sitemap indexes, checks `robots.txt`, identifies itself, uses a conservative delay, retries failures, and commits each article independently. Content hashes distinguish additions and changes. The crawler restarts idempotently after interruption. Removed pages are marked inactive only after a complete, error-free, unskipped sitemap pass; a truncated or partial pass must not delete data.

Article text is indexed with SQLite FTS5 for local retrieval. When an Anthropic key is configured, Claude describes up to three screenshots per article and answers from retrieved article text with numbered citations. The API exposes ingestion, article listing, questions, escalations and expert-answer resolution. A daily scheduler refreshes the sitemap. An unanswered question creates an escalation; a resolved expert answer is stored for future retrieval.

Trade-off: SQLite FTS5 keeps local setup simple and reproducible. It is lexical retrieval rather than a dense vector database; a production deployment should benchmark a vector index or hybrid retrieval against the same evaluation set. Image processing is optional until the Anthropic key is configured.

## 4. Task 2 — Inbox Agent

The TypeScript service classifies incoming emails, asks Task 1 for supporting knowledge, drafts an empathetic reply, and stores the original draft. A human can send unchanged, edit, or reject. Only unchanged human-sent drafts increase a category's streak. Twenty consecutive unchanged sends enable that category. An edit or rejection resets the streak and disables autonomy. The demo outbox is deliberately local; production email delivery requires a configured provider and security review.

## 5. Task 3 — Meeting to Scope

The Python service processes long transcripts in bounded chunks, extracts requirements with source offsets, calls Task 1 for product feasibility, creates a task list with hour ranges and a proposal, and stores an approved baseline. Follow-up meetings are compared with the approved baseline, not the last generated draft. New requests are flagged as potentially out of scope. A human approval record is required before a version is considered approved. External proposal delivery is not configured.

## 6. Model choices and measurement

Claude is the generation and image-understanding model. The model name is configurable through `CLAUDE_MODEL`; use two currently available Claude models for the required 20–30-case comparison. Do not claim a winner until both models have been run on the same cases and quality, latency, token use and cost are recorded in `EVALS.md`. Retrieval and classification are deterministic local components so their behavior can be tested separately from generation.

## 7. Safety and failure handling

- If the Knowledge Brain is unavailable, the Inbox Agent drafts a verification message rather than inventing product facts.
- Unsupported knowledge questions are escalated.
- Partial sitemap runs cannot deactivate articles.
- The Inbox Agent never auto-sends before the unchanged-draft threshold; edits and rejections revoke autonomy.
- Meeting proposals remain drafts until a named human approves them.
- External email and proposal sending are intentionally disabled in this demonstration.

## 8. Deliberately deferred

A production vector database, real mailbox OAuth/webhooks, outbound email delivery, external proposal delivery, role-based access control, multi-tenant isolation, richer visual interface, and production monitoring are deferred. These require credentials, security review, deployment decisions, and real user data. The included synthetic meeting transcripts must be replaced by real role-play recordings before final submission.
