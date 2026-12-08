# AGENTS.md

Guidance for AI coding agents (and humans) working in this repository.

## What this is

**Hound-AI** is an enterprise knowledge assistant: users upload documents, then ask questions and get answers grounded in those documents (RAG).

- **Backend:** FastAPI (`app/main.py`), served by uvicorn on port 8000.
- **Orchestration:** LangGraph (`app/graph.py`).
- **Models:** Amazon Bedrock. Titan Text Embeddings v2 (1024 dimensions) for vectors, Nova Lite for answers (`app/aws.py`).
- **Vectors:** Pinecone, one namespace per tenant (`app/vector.py`).
- **Storage:** Amazon S3 for original files; browsers upload directly with presigned URLs.
- **Database:** PostgreSQL on Render (`app/db.py`, schema in `infra/schema.sql`).
- **Observability:** LangSmith tracing (`app/observability.py`), APAC endpoint, project `hound-ai`.
- **Frontend:** plain HTML, CSS and JavaScript (`app/templates/index.html`, `app/static/`). No build step, no framework.

It is a teaching/reference implementation and is **not production-secure as shipped**. See "Known limitations" below.

The project was renamed from an earlier name. Use **Hound-AI** for display text, `hound-ai` for resource names and `hound` for short identifiers. Do not reintroduce the old name.

## Repository layout

```
app/
  main.py           FastAPI routes, request models, HITL keyword check, UI serving
  graph.py          LangGraph workflow: guard → retrieve → generate | no_evidence → validate
  rag.py            Re-exports chat() from graph.py
  aws.py            boto3 clients, Titan embeddings, Nova chat call and system prompt
  vector.py         Pinecone index creation, upsert, search, delete (tenant namespaces + ACL filter)
  db.py             connection() context manager (new psycopg connection each call) and audit() helper
  memory.py         Chat history load/save (chat_messages table)
  guardrails.py     Deterministic regex input/output checks
  demo_context.py   Hard-coded demo Principal (no real auth)
  observability.py  LangSmith helpers: trace(), conversation(), record_llm(), flush()
  config.py         pydantic-settings; reads .env
  templates/, static/  Dashboard UI
worker/ingest.py    Parse PDF/DOCX/TXT/MD → chunk → embed → upsert → mark document ready
infra/schema.sql    Tables: documents, chat_messages, approvals, feedback, audit_events
scripts/init_db.py  Applies infra/schema.sql to DATABASE_URL (safe to rerun)
test.py, test/bedrock_test.py  Manual smoke scripts, not an automated test suite
docs/               Setup guides, architecture diagram, project PDF
.github/workflows/cicd.yaml  CI/CD pipeline
```

## Running locally

Python 3.12 (the Docker image uses 3.12; CI checks syntax with 3.11, so avoid 3.12-only syntax).

```bash
pip install -r requirements.txt
cp .env.example .env        # then fill in real values; never commit .env
python scripts/init_db.py   # create tables (needs DATABASE_URL)
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- UI at `http://127.0.0.1:8000/`, API docs at `/api/docs`.
- `/health/live` always answers; `/health/ready` checks the database.
- Real AWS, Pinecone and Postgres credentials are needed for anything beyond the health endpoints. There are no local mocks.
- Ingestion is **synchronous**: `POST /api/documents/complete` calls `worker.ingest.process_s3_key` inside the request. There is no separate worker process or queue.

## Checks before you finish

There is no unit-test suite or linter configured. At minimum run what CI runs:

```bash
python -m compileall -q app worker scripts
```

If you add tests, use pytest under `test/` and add the step to the `integration` job in `cicd.yaml`.

## Branches and deployment

- **`main`** is the working branch. Pushing to `main` does **not** deploy.
- **`production`** is protected: no direct pushes (admins included), no force pushes, no deletion. Changes arrive only through a pull request from `main`.
- **Merging into `production` triggers the full CI/CD pipeline** (`.github/workflows/cicd.yaml`), and so does a manual dispatch:
  1. `integration`: syntax check on ubuntu-latest.
  2. `build-and-push-ecr-image`: builds the Docker image and pushes it to Amazon ECR, tagged with the commit SHA.
  3. Deploy: runs on a **self-hosted runner labelled `hound-ai-ec2`**, validates every required secret, then replaces the `hound-ai` container on EC2 (port 8000) and checks its health.
- Agents must not merge to `production`, run the workflow, or change branch protection unless the user explicitly asks.
- A README-only change does not trigger the pipeline (`paths-ignore`).

## Configuration and secrets

- Settings come from `.env` via `app/config.py`; field names map to upper-case env vars (`pinecone_index_name` → `PINECONE_INDEX_NAME`).
- `.env` is git-ignored. Never commit it, print its values, or paste credentials into code, docs or commit messages. `.env.example` holds placeholders only.
- The deploy job requires these as GitHub secrets: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, S3_BUCKET, BEDROCK_EMBED_MODEL, BEDROCK_CHAT_MODEL, EMBED_DIM, PINECONE_API_KEY, PINECONE_INDEX_NAME, PINECONE_CLOUD, PINECONE_REGION, PINECONE_READY_TIMEOUT, DATABASE_URL, LANGSMITH_API_KEY, HITL_ENABLED, MEMORY_TURNS. LANGSMITH_TRACING, LANGSMITH_ENDPOINT and LANGSMITH_PROJECT are not secret and are set directly in the workflow. If you add a setting the app needs at runtime, add it to `config.py`, `.env.example`, the secret validation list and the container's `docker run` env in `cicd.yaml`.
- `EMBED_DIM` must match the Pinecone index dimension (1024 for Titan v2). Changing the embedding model means a new index and re-ingesting documents.

## Conventions

- Keep the existing compact style in `app/` (short functions, minimal abstraction); match the file you are editing rather than reformatting it.
- Every tenant-scoped query must filter on `tenant_id`, and Pinecone calls must use the tenant namespace from `vector.namespace()`. Get identity from the `principal` dependency, never from request bodies.
- Record security-relevant events with `db.audit()` (blocked input/output, approval requests and decisions, uploads).
- Use parameterised SQL (`%s` placeholders). Never build SQL with string formatting.
- Schema changes go in `infra/schema.sql` using `CREATE ... IF NOT EXISTS` / additive `ALTER`s so `scripts/init_db.py` stays safe to rerun. There is no migration tool.
- **Tracing (LangSmith):**
  - LangGraph nodes are traced automatically. Do **not** put `@trace` on graph nodes; it creates duplicate runs.
  - Use `@trace(name, run_type=...)` from `app/observability.py` only for work LangGraph can't see: Bedrock (`llm` / `embedding`), Pinecone (`retriever` / `tool`), ingestion.
  - Keep large or sensitive values out of traces with `process_inputs` / `process_outputs` (embedding vectors are already reduced to their dimension count). Never put secrets in inputs, outputs or metadata.
  - Chat turns run inside `conversation(thread_id, tenant)` so every run carries `thread_id`; new entry points that handle a conversation should do the same.
  - Call `record_llm(model, usage)` inside new Bedrock calls so model and token usage are recorded.
  - Scripts that exit after tracing must call `flush()` first; the FastAPI app already does on shutdown.
- Allowed upload types are PDF, DOCX, TXT and MD; keep `main.py` and `worker/ingest.py` in step if this changes.
- The UI has no build step: edit files in `app/static/` directly, and bump the `?v=` query string on the stylesheet/script tag in `index.html` when you change them.

## Known limitations (don't "fix" silently; raise them)

- **No authentication.** `app/demo_context.py` returns a fixed admin principal for every request.
- **HITL is keyword-based** (`delete`, `export`, `send to`, `update policy` in `main.py`) and only records an approval; approving does not execute anything.
- **Guardrails are regexes** in `app/guardrails.py`; they are a demo control, not a security boundary.
- **Deploy has downtime and no rollback:** the old container is removed before the new one starts.

## Docs

- `README.md` is the main guide; `docs/1.` and `docs/2.` cover setup, `docs/3.` the build order.
- `docs/Hound-AI Architecture Diagram.png` and `docs/Hound-AI_Project_docs.pdf` are rendered images/PDFs. They cannot be edited as text; if architecture changes, regenerate them rather than leaving them stale, and mention it to the user.
