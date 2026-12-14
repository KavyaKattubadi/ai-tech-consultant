# AI Tech Consultant

One connected application with a shared Python Knowledge Brain, a TypeScript Inbox Agent, and a Python Meeting-to-Scope service. Tasks 2 and 3 call Task 1 over HTTP; they do not contain a second copy of its retrieval logic.

## Run

1. Install Docker Desktop.
2. Copy `.env.example` to `.env`. To enable live Claude-generated answers, configure a valid Anthropic API key with API billing enabled. A regular Claude web subscription does not provide API access. Replace the crawler contact email with a real contact address.
3. From this folder run: `docker compose up --build`.
4. Open the Knowledge Brain at `http://localhost:8001/docs`, Inbox Agent at `http://localhost:3002`, and Meeting-to-Scope at `http://localhost:8003/docs`.
5. Load the 50 sample emails once: `docker compose exec task2 npm run seed`.
6. Start the first help-centre crawl from `POST /ingestion/run` in the Knowledge Brain docs. It runs politely and may take time. Do not repeatedly start it.

The Inbox Agent's “send” action writes to a local demo outbox. No real customer email is sent. The Meeting-to-Scope approval endpoint records approval but does not send a proposal externally.

## Project map

- `task1-knowledge-brain/` — polite sitemap crawler, article and screenshot ingestion, SQLite FTS retrieval, Claude-grounded answers, citations, daily refresh, expert escalation and memory.
- `task2-inbox-agent/` — strict TypeScript service, 50 sample customer emails, classification, Knowledge Brain API calls, drafts, review, feedback and 20-unchanged-draft autonomy gate.
- `task3-meeting-to-scope/` — staged transcript processing, requirement evidence, Task 1 feasibility checks, task estimates, proposal, baseline diff and human approval.
- `evaluations/` — 20 designed evaluation cases per task. They are test specifications, not claimed test results.
- `docs/` — architecture, evaluation record, AI assistant log and demo outline.

## Important honesty notes

This is a runnable project scaffold, not proof that the live help centre has been crawled or that evaluation targets have been achieved. The first crawl, API-key setup, model comparison, measured evaluation runs, real three-person/role-play meeting recordings, GitHub history and demo recording still need to be completed and recorded. The three transcripts currently included are clearly marked synthetic examples; replace them with actual role-play recordings/transcripts before submission.
