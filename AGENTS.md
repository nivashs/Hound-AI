# AGENTS.md

Guidance for AI coding agents (and humans) working in this repository.

## What this is

**Hound-AI** is a college knowledge assistant (RAG): teachers upload documents, and everyone asks questions and gets answers grounded in the documents their role may read.

- **Roles:** `admin`, `teacher`, `student`, signed in with seeded demo accounts (`app/auth.py`). A role is its user's only access group.
- **File access:** each document is for `everyone` or `teachers` only (`AUDIENCES` in `app/auth.py`), stored in `documents.allowed_groups` and copied onto every chunk's Pinecone metadata. `app/vector.py:search` filters on it, so students can never retrieve teacher-only chunks.
- **Behaviour:** students get a tutor-style system prompt; teachers and admins get direct answers (`ROLE_PROMPTS` in `app/llm.py`).

- **Backend:** FastAPI (`app/main.py`), served by uvicorn on port 8000.
- **Orchestration:** LangGraph (`app/graph.py`).
- **Models:** switchable per job with `CHAT_PROVIDER` and `EMBED_PROVIDER` (`bedrock` or `gemini`, `app/llm.py`).
  - Bedrock in Singapore (`ap-southeast-1`, `app/aws.py`): Cohere Embed Multilingual v3 (1024 dimensions) for vectors, Nova Lite through the `apac.` inference profile for answers. `embed()` also accepts Titan v2 if `BEDROCK_EMBED_MODEL` is changed.
  - Gemini API (`app/gemini.py`): `gemini-embedding-2` at 1024 dimensions, and `GEMINI_CHAT_MODEL` for answers.
- **Vectors:** Pinecone, one namespace per tenant (`app/vector.py`).
- **Storage:** Amazon S3 for original files; browsers upload directly with presigned URLs.
- **Database:** PostgreSQL on Neon (`app/db.py`, schema in `infra/schema.sql`).
- **Observability:** LangSmith tracing (`app/observability.py`), APAC endpoint, project `hound-ai`.
- **Frontend:** plain HTML, CSS and JavaScript (`app/templates/index.html`, `app/static/`). No build step, no framework.

It is a teaching/reference implementation and is **not production-secure as shipped**. See "Known limitations" below.

The project was renamed from an earlier name. Use **Hound-AI** for display text, `hound-ai` for resource names and `hound` for short identifiers. Do not reintroduce the old name.

## Repository layout

```
app/
  main.py           FastAPI routes, request models, role checks, HITL keyword check, UI serving
  auth.py           Demo sign-in: users table, scrypt hashes, session cookie, Principal, require(), AUDIENCES
  graph.py          LangGraph workflow: guard → retrieve → generate | no_evidence → validate. A question that asks several things is also searched part by part
  rag.py            Re-exports chat() from graph.py
  llm.py            Provider switch: role-specific system prompts, embed() and answer() routed to Bedrock or Gemini
  aws.py            boto3 clients and the Bedrock provider (Cohere v3 / Titan v2 embeddings, Nova chat)
  gemini.py         The Gemini provider (google-genai): embeddings and chat. Get the client from client(), which is locked
  vector.py         Pinecone index creation, upsert, search, delete (tenant namespaces + ACL filter)
  db.py             connection() context manager (new psycopg connection each call) and audit() helper
  memory.py         Chat history load/save, private to each user (chat_messages.user_sub)
  limits.py         How many questions one-click visitors may ask: per visitor and hour, and for all of them per day
  viewer.py         Opening a document: short-lived S3 links, and Word/Markdown/text content for templates/document.html
  guardrails.py     Deterministic regex input/output checks; release() scans an answer while it streams
  streaming.py      Server-sent events: runs a chat turn in a thread and sends its pieces to the browser
  observability.py  LangSmith helpers: trace(), conversation(), record_llm(), flush()
  config.py         pydantic-settings; reads .env
  templates/, static/  Dashboard and login UI. js/app.js: shell, documents, approvals, metrics; js/docs.js: the Documents page; js/chat.js: the chat;
                    js/markdown.js: renders model answers as DOM nodes (never innerHTML)
worker/ingest.py    Parse PDF/DOCX/TXT/MD → chunk → embed → upsert → mark document ready
infra/schema.sql    Tables: documents, chat_messages, approvals, feedback, audit_events, users
scripts/reindex.py  Embeds every passage again in place; run it after changing worker.ingest.searchable()
scripts/init_db.py  Applies infra/schema.sql and seeds the demo accounts from DEMO_PASSWORD (safe to rerun)
test/test_access.py Automated tests (pytest; Pinecone, Bedrock, Gemini and Postgres stubbed)
evals/              Answer-quality check: questions.json (58 questions with rules) and run.py, which scores the real app (in LangSmith with --record)
test/bedrock_test.py, test/gemini_test.py  Manual smoke scripts that call real AWS or Gemini (not collected by pytest)
samples/            24 fictional documents (everyone / teachers-only / edge-cases) and a test script; rebuilt by samples/build_samples.py. The live demo uses them, and evals/ depends on their facts
docs/               Guides (setup, deployment, browse-the-database), screenshots/ (retake them when the UI changes), and the overview PDF with its source and build script
journal/            Dated work log (YYYY-MM-DD.md): decisions, infrastructure outside the repo, gotchas, open items. Read the latest entry first
.github/workflows/cicd.yaml  CI/CD pipeline
```

## Running locally

Python 3.12 (the Docker image uses 3.12; CI checks syntax with 3.11, so avoid 3.12-only syntax).

```bash
pip install -r requirements.txt
cp .env.example .env        # then fill in real values, including SESSION_SECRET and DEMO_PASSWORD; never commit .env
python scripts/init_db.py   # create tables and the admin/teacher/student accounts (needs DATABASE_URL)
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- UI at `http://127.0.0.1:8000/` (redirects to `/login`), API docs at `/api/docs`. Sign in as `admin`, `teacher` or `student` with `DEMO_PASSWORD`.
- The app refuses to start without `SESSION_SECRET`.
- `DEMO_LOGIN=true` makes the login page's demo buttons sign in with one click (`POST /auth/demo/{role}`), no password. It is off by default and in the deploy workflow, because it lets anyone sign in as admin.
- `DEMO_LOGIN_ROLES` allows one-click sign-in for listed roles only (`auth.demo_roles()`). Production sets `student,teacher`, so visitors can try the site while admin still needs the password. Anyone can therefore sign in as teacher and read teacher-only documents, but one-click teachers can't upload or delete (`Principal.may_upload`, `may_delete`); never add `admin` there.
- `/health/live` always answers; `/health/ready` checks the database.
- Real AWS, Pinecone and Postgres credentials are needed for anything beyond the health endpoints. There are no local mocks.
- Ingestion is **synchronous**: `POST /api/documents/complete` calls `worker.ingest.process_s3_key` inside the request. There is no separate worker process or queue.

## Checks before you finish

Run what CI runs (no linter is configured):

```bash
python -m compileall -q app worker scripts
pip install -r requirements-dev.txt && pytest -q
```

Tests live in `test/test_*.py` and must not call real AWS, Gemini, Pinecone or Postgres; stub them like `test/test_access.py` does. Any change to roles, audiences, the search filter or route permissions needs a test there.

After changing a prompt, model, chunking, `MIN_RELEVANCE` or `SEARCH_LIMIT`, also run `python evals/run.py --repeat 3` and compare the score with the current baseline, which the journal gives. Add `--record <change>` only for a run worth keeping: it uses 174 LangSmith traces, and the monthly limit has run out before. `--only <ids>` asks just some questions, which is cheaper while you work. It calls the real models and index, so it is not part of CI. Keep each question's `id` when you edit it, because LangSmith matches runs by it.

## Branches and deployment

- **`main`** is the working branch. Pushing to `main` does **not** deploy.
- **`production`** is protected: no direct pushes (admins included), no force pushes, no deletion. Changes arrive only through a pull request from `main`.
- **Merging into `production` triggers the full CI/CD pipeline** (`.github/workflows/cicd.yaml`), and so does a manual dispatch:
  1. `integration`: syntax check and `pytest` on ubuntu-latest.
  2. `build-and-push-ecr-image`: builds the Docker image and pushes it to Amazon ECR, tagged with the commit SHA.
  3. Deploy: runs on a **self-hosted runner labelled `hound-ai-ec2`**, validates every required secret, then replaces the `hound-ai` container on EC2 (port 8000) and checks its health.
- Agents must not merge to `production`, run the workflow, or change branch protection unless the user explicitly asks.
- A README-only change does not trigger the pipeline (`paths-ignore`).

## Configuration and secrets

- Settings come from `.env` via `app/config.py`; field names map to upper-case env vars (`pinecone_index_name` → `PINECONE_INDEX_NAME`).
- `.env` is git-ignored. Never commit it, print its values, or paste credentials into code, docs or commit messages. `.env.example` holds placeholders only.
- Deploys use **no stored AWS keys**: the build job assumes the `hound-ai-github-deploy` role through GitHub OIDC (repository variable `AWS_DEPLOY_ROLE_ARN`), and the EC2 server, its runner and the container use the `hound-ai-ec2` instance role. Don't reintroduce `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` in the workflow; widen a role's policy instead. The deploy role trusts GitHub's immutable subject `repo:nivashs@154258573/Hound-AI@1486705270:environment:production`; renaming the repository or environment breaks the deploy until the trust policy is updated.
- The deploy job requires these as secrets in the GitHub `production` environment: S3_BUCKET, BEDROCK_EMBED_MODEL, BEDROCK_CHAT_MODEL, EMBED_DIM, PINECONE_API_KEY, PINECONE_INDEX_NAME, PINECONE_CLOUD, PINECONE_REGION, PINECONE_READY_TIMEOUT, DATABASE_URL, LANGSMITH_API_KEY, SESSION_SECRET, HITL_ENABLED, MEMORY_TURNS, and GEMINI_API_KEY when either provider is `gemini`; CLOUDFLARE_TUNNEL_TOKEN (optional) starts the Cloudflare Tunnel that serves hound.nivash.xyz; to rotate it, follow `docs/deployment.md` → "Rotate the Cloudflare Tunnel token" (the user copies the token and runs the commands; agents never handle its value). TUNNEL_ONLY (default false) is a repository variable: when true the app binds to localhost, cookies are Secure and FORWARDED_ALLOW_IPS trusts the tunnel. AWS_DEPLOY_ROLE_ARN, AWS_REGION, ECR_REPOSITORY_NAME, CHAT_PROVIDER, EMBED_PROVIDER, GEMINI_CHAT_MODEL, GEMINI_EMBED_MODEL and GEMINI_THINKING_LEVEL are repository Actions variables (defaults where unset: ap-southeast-1, hound-ai, bedrock, bedrock, gemini-3.5-flash-lite, gemini-embedding-2, low). TENANT_ID, COOKIE_SECURE, DEMO_LOGIN, DEMO_LOGIN_ROLES, DEMO_QUESTIONS_PER_HOUR, DEMO_QUESTIONS_PER_DAY, VISITOR_IP_HEADER, LANGSMITH_TRACING, LANGSMITH_ENDPOINT and LANGSMITH_PROJECT are not secret and are set directly in the workflow. If you add a setting the app needs at runtime, add it to `config.py`, `.env.example`, the secret validation list and the container's `docker run` env in `cicd.yaml`.
- `EMBED_DIM` must match the Pinecone index dimension (1024 for Cohere Embed v3, Titan v2 and Gemini embeddings). Changing the embedding model means a new index and re-ingesting documents, because vectors from different models are not comparable.
- Call models through `app/llm.py` (`embed`, `answer`), never a provider module directly, so the switch keeps working. A new provider needs `embed(text, kind)` and `answer(system, prompt)` and an entry in `PROVIDERS`; `stream(system, prompt)` is optional. Without it (Bedrock today) the whole answer arrives in one piece. Adding it for Bedrock needs `bedrock:InvokeModelWithResponseStream` on the `hound-ai-app` user and the `hound-ai-ec2` role.
- Passages are embedded with their document's name in front (`worker.ingest.searchable`), so file names matter: `cs101_course_outline.docx` is found by "CS101", `final_v2.docx` is not.
- Both providers embed chunks and questions differently (Cohere `input_type`, Gemini `task_type`): pass `kind='query'` to `embed()` for anything a user asks.
- Each embedding provider has its own Pinecone namespace (`tenant-<id>` for Bedrock, `tenant-<id>-gemini`), so vectors are never mixed. Switching `EMBED_PROVIDER` hides documents indexed by the other provider until they are re-uploaded; switching `CHAT_PROVIDER` needs nothing else.
- AWS resources live in Singapore (`ap-southeast-1`): the S3 bucket, and Bedrock calls. The app's IAM user `hound-ai-app` may only `s3:PutObject`/`s3:GetObject`/`s3:DeleteObject` under `tenants/*` in the bucket and invoke the two configured models; widen that policy if you add an AWS call. Pinecone's free plan keeps the index in `us-east-1`.

## Conventions

- Keep the existing compact style in `app/` (short functions, minimal abstraction); match the file you are editing rather than reformatting it.
- Every tenant-scoped query must filter on `tenant_id`, and Pinecone calls must use the tenant namespace from `vector.namespace()`. Get identity from the `principal` dependency (or `require(...)` for role checks), never from request bodies.
- Access control is enforced by data filters, not prompts: document visibility comes from `allowed_groups` in Postgres and Pinecone. Role prompts only shape how allowed documents are used. Chat history queries filter on `user_sub` as well as `tenant_id`. Each answer's sources are saved in `chat_messages.sources`; `memory.list_messages` blanks the excerpt of any document that is deleted or that the user may not read, so never return that column directly.
- The audience is fixed at upload. Changing it would need every chunk's Pinecone metadata updated too, so it is not supported; delete and re-upload instead.
- **Deleting documents:** `DELETE /api/documents/{id}` marks the row `retired`, then removes the Pinecone chunks (every provider's namespace), the S3 file and last the row, so a failed delete stays listed and can be repeated. `Principal.may_delete()` decides who may: admins, and teachers for their own uploads. One-click sign-ins may not, because every visitor to the live site shares the teacher account that owns the sample documents. Chunk ids must keep starting with `<document id>:`. A `pending` or `processing` upload under 15 minutes old can't be deleted; if an older one is still running, `worker/ingest.py` sees the row is gone or `retired` and removes its own chunks, so keep the `AND status='processing'` on its final updates.
- **Question limits:** any route that calls a model for a user must depend on `limits.asker` instead of `principal`. Visitors share accounts, so they are told apart by address, from `VISITOR_IP_HEADER` (`CF-Connecting-IP` in production, only while `TUNNEL_ONLY` is true). Never use `X-Forwarded-For` for this, because visitors can fake it. The counts are in memory, so running more than one process would need a shared store.
- **Opening documents:** `GET /documents/{id}` is the only way to a file. It applies the same tenant and role filter as the list, and only then creates a 60-second S3 link or renders the text. Never return `s3_key` or a file link from any other route, and keep document text escaped in `document.html`.
- **Streaming:** `/api/chat` and `/api/chat/stream` share `screen()` and `take_turn()` in `main.py`, so both apply the same checks and role filter. Streamed text must go through `guardrails.release()`, which keeps back the last `HOLD_BACK` characters so a secret is recognised before any of it is shown. If you add a `SENSITIVE_OUTPUT` pattern that needs more text than that to match, raise `HOLD_BACK`.
- Record security-relevant events with `db.audit()` (blocked input/output, approval requests and decisions, uploads).
- Use parameterised SQL (`%s` placeholders). Never build SQL with string formatting.
- Schema changes go in `infra/schema.sql` using `CREATE ... IF NOT EXISTS` / additive `ALTER`s so `scripts/init_db.py` stays safe to rerun. There is no migration tool.
- **Tracing (LangSmith):**
  - LangGraph nodes are traced automatically. Do **not** put `@trace` on graph nodes; it creates duplicate runs.
  - Use `@trace(name, run_type=...)` from `app/observability.py` only for work LangGraph can't see: Bedrock (`llm` / `embedding`), Pinecone (`retriever` / `tool`), ingestion.
  - Keep large or sensitive values out of traces with `process_inputs` / `process_outputs` (embedding vectors are already reduced to their dimension count). Never put secrets in inputs, outputs or metadata.
  - Chat turns run inside `conversation(thread_id, tenant)` so every run carries `thread_id`; new entry points that handle a conversation should do the same.
  - Call `record_llm(model, input_tokens, output_tokens, provider)` inside new model calls so provider, model and token usage are recorded.
  - Scripts that exit after tracing must call `flush()` first; the FastAPI app already does on shutdown.
- Allowed upload types are PDF, DOCX, TXT and MD; keep `main.py` and `worker/ingest.py` in step if this changes.
- The UI has no build step: edit files in `app/static/` directly, and bump the `?v=` query string on the stylesheet/script tag in `index.html` when you change them.

## Known limitations (don't "fix" silently; raise them)

- **Demo accounts, not production identity.** Three seeded users share `DEMO_PASSWORD`; there is no sign-up, password reset, MFA, lockout or SSO.
- **HITL is keyword-based** (`delete`, `export`, `send to`, `update policy` in `main.py`) and only records an approval; approving does not execute anything.
- **Tutor mode is a prompt**, so a determined student can sometimes talk the model out of it. It does not protect teacher-only files; the search filter does.
- **Guardrails are regexes** in `app/guardrails.py`; they are a demo control, not a security boundary.
- **Deploy has downtime and no rollback:** the old container is removed before the new one starts.

## Docs

- **Start with `journal/`:** its latest entry describes the current production setup (AWS, Cloudflare, GitHub settings) and the open items. When you finish a meaningful piece of work, add or extend the entry for that day, with no secrets.
- `README.md` is the main guide. `docs/setup.md` covers running the app locally, `docs/deployment.md` covers AWS, GitHub and Cloudflare.
- **The architecture diagrams live in `README.md`** as Mermaid blocks under `<!-- diagram: NAME -->` comments. Change them there when the architecture changes, and keep label lines under about 26 characters, because Mermaid wraps longer ones. Leave the bottom-right corner empty: GitHub draws its zoom buttons there.
- **`docs/hound-ai-overview.pdf` is generated.** Edit `docs/src/overview.html`, then run `python docs/build_overview.py`. It copies the diagrams from the README, so rebuild it after changing a diagram too, and look at every page.
