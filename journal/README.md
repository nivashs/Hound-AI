# Journal

A dated log of what was done on Hound-AI, why, and what's still open, so a person or an AI agent can pick up the work quickly without re-reading old conversations.

- **One file per working day:** `YYYY-MM-DD.md`, for example `2026-12-12.md`. A session that spans days goes under the day it ended.
- **What each entry covers:** start with a short TL;DR, then cover what changed (with commit hashes), how things are set up now, the gotchas hit, open items, and useful commands.
- **Where to look for what:**
  - Code and conventions live in `AGENTS.md` and `README.md`.
  - The journal records history and decisions, including anything that lives outside the repo: AWS, Cloudflare, GitHub settings, accounts.
- **Never write secrets here:** no API keys, tokens, passwords, connection strings, or the AWS account ID. The repository is public.
- **Newest first:** read the latest entry to know the current state, then follow its open items.

| Date | Summary |
|---|---|
| [2026-12-24](2026-12-24.md) | Answer-quality test set in LangSmith; fix for simultaneous first requests to Gemini; docs rewritten with new diagrams |
| [2026-12-23](2026-12-23.md) | Chat redesign: full-height scrolling, streaming answers with Stop, clickable citations; document delete |
| [2026-12-21](2026-12-21.md) | One-click demo sign-in for student and teacher (`DEMO_LOGIN_ROLES`), Cloudflare rate limit extended |
| [2026-12-17](2026-12-17.md) | Bedrock quota approved and Cohere subscribed; tunnel token rotation runbook |
| [2026-12-12](2026-12-12.md) | AWS Singapore setup, Gemini provider switch, ingestion fixes, first production deploy with IAM roles, `hound.nivash.xyz` behind a Cloudflare Tunnel |
