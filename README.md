<div align="center">

# Hound-AI

### A college knowledge assistant that only shows people what their role allows

**[Try the live demo](https://hound.nivash.xyz)**: sign in as a student or teacher with one click

[Screenshots](#screenshots) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Testing](#testing) · [Deployment](#deployment) · [API](#api) · [Limitations](#limitations)

</div>

---

Teachers upload course documents and choose who can read each one. Students and teachers then ask questions in plain language and get answers with links to the source.

What makes it different from a plain chatbot over your files:

- **Students can't reach teacher-only material.** Answer keys are filtered out of the search itself, so the AI model never sees them when a student asks.
- **Answers depend on your role.** Students are guided through homework. Teachers get direct answers.
- **Every answer cites its sources**, down to the page.
- **Quality is measured.** 58 test questions check that answers are correct, cited and free of leaks.

Built with FastAPI, LangGraph, Pinecone, PostgreSQL and a choice of Google Gemini or Amazon Bedrock, and deployed to AWS through GitHub Actions. It is a portfolio project, not a production system: see [Limitations](#limitations).

## Screenshots

**Same question, different role.** A student is guided through the method. A teacher gets the answer, from an answer key that students can't see.

| Student | Teacher |
| --- | --- |
| ![A student asks for a worksheet answer. The assistant declines to give it and walks through the method instead.](docs/screenshots/student-tutor.png) | ![A teacher asks the same question and gets the final answer, with a citation.](docs/screenshots/teacher-direct.png) |

**Answers cite their sources.** Clicking a citation number opens the passage it came from.

![An answer about the late submission policy, with the cited handbook passage open below it.](docs/screenshots/chat-sources.png)

<details>
<summary><b>More: document library and sign-in</b></summary>

Teachers choose who can read each document when they upload it.

![The document library, where each file is marked Everyone or Teachers only.](docs/screenshots/documents.png)

![The sign-in page, with one-click demo accounts.](docs/screenshots/login.png)

</details>

The screenshots show the live demo with a fictional set of [sample documents](samples/README.md).

## How it works

### The system

<!-- diagram: system -->
```mermaid
flowchart LR
    B["<b>Browser</b>"]
    APP["<b>Hound-AI</b><br/>FastAPI and LangGraph<br/>on Amazon EC2"]
    PC[("<b>Pinecone</b><br/>searchable passages")]
    PG[("<b>PostgreSQL</b><br/>accounts and chats")]
    AI["<b>Gemini or Bedrock</b><br/>AI models"]
    LS["<b>LangSmith</b><br/>traces and scores"]
    S3[("<b>Amazon S3</b><br/>original files")]

    B <-->|"HTTPS, through<br/>Cloudflare"| APP
    APP --> PC
    APP --> PG
    APP --> AI
    APP -.-> LS
    APP --> S3
    B -->|"direct upload"| S3
    %% Empty columns on the right: GitHub draws its zoom buttons over that corner.
    PG ~~~ gap1[" "] ~~~ gap2[" "]
    classDef key fill:#ede9fe,stroke:#5b21b6,stroke-width:2px,color:#1f2328
    classDef gap fill:none,stroke:none
    class APP key
    class gap1,gap2 gap
```

When a teacher uploads a file, the browser sends it straight to S3, using a link that expires after 5 minutes. The app then extracts the text, splits it into passages, turns each one into a vector and stores it in Pinecone, tagged with the roles that may read it.

### How a question is answered

<!-- diagram: question -->
```mermaid
flowchart TD
    Q["<b>A signed-in user<br/>asks a question</b>"] --> G{"What kind<br/>of request?"}
    G -->|"attack, or asks<br/>for secrets"| R["Refused"]
    G -->|"question"| S["<b>Search only the passages<br/>this role may read</b>"]
    G -->|"action, such as<br/>deleting a file"| A["Sent to an admin<br/>for approval"]
    S --> F{"Anything<br/>relevant?"}
    F -->|no| N["Says it found<br/>no evidence"]
    F -->|yes| M["Model writes the answer:<br/>guidance for students,<br/>direct for teachers"]
    M --> O["Checked for secrets<br/>while it streams"]
    O --> D["<b>Answer with sources</b>,<br/>saved to a private history"]
    classDef key fill:#ede9fe,stroke:#5b21b6,stroke-width:2px,color:#1f2328
    class S key
```

### How access is enforced

Access is enforced in the data, not by asking the model to keep a secret.

1. A teacher uploads a file and marks it **Everyone** or **Teachers only**.
2. The allowed roles are saved with the document in PostgreSQL, and copied onto each of its passages in Pinecone.
3. Every search includes the signed-in user's role as a filter, so Pinecone never returns a passage that role may not read.
4. Opening a document checks the same roles. PDFs then open from a storage link that expires after a minute.
5. A reopened chat checks access again, and hides the excerpt of any document that was deleted or that the user may not read.

| | Student | Teacher | Admin |
| --- | :---: | :---: | :---: |
| Ask questions, with a private chat history | ✓ | ✓ | ✓ |
| Get answers from *Everyone* documents | ✓ | ✓ | ✓ |
| Get answers from *Teachers only* documents | | ✓ | ✓ |
| Upload documents | | with password | ✓ |
| Delete documents | | own uploads | ✓ |
| Review approvals and metrics | | | ✓ |

Teachers can upload and delete only after signing in with a password, because everyone who uses the one-click demo shares the same teacher account.

### Technology

| Part | Technology | Why it's here |
| --- | --- | --- |
| Backend | Python, FastAPI | API, sign-in and role checks |
| Workflow | LangGraph | Runs the steps of each answer |
| AI models | Google Gemini or Amazon Bedrock (Cohere Embed v3, Nova Lite) | Embeddings and answers, switchable by setting. The live demo uses Gemini |
| Search | Pinecone | Finds relevant passages, filtered by role |
| Database | PostgreSQL on Neon | Accounts, documents, chats, approvals and an audit log |
| Files | Amazon S3 | Original documents, in a private bucket |
| Frontend | HTML, CSS and JavaScript | No framework and no build step |
| Monitoring | LangSmith | One trace per question, with model, tokens and searches |
| Hosting | Docker, Amazon EC2, Cloudflare Tunnel | The server accepts no inbound connections |
| Delivery | GitHub Actions, Amazon ECR | Tests, builds and deploys, with no stored AWS keys |

## Quick start

You need Python 3.11 or newer, and accounts with Pinecone, Neon and AWS (for S3). For the AI models, use a Gemini API key or Amazon Bedrock. The [setup guide](docs/setup.md) explains how to create each one.

```bash
git clone https://github.com/nivashs/Hound-AI.git
cd Hound-AI
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # then fill in your own values
python scripts/init_db.py        # creates the tables and demo accounts
python -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000> and sign in as `student`, `teacher` or `admin` with the `DEMO_PASSWORD` you set. To have something to ask about, upload the [sample documents](samples/README.md) as a teacher, using the password.

## Testing

### Automated tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

They need no cloud accounts and run before every deployment. Among other things, they prove that a student's search never returns a teacher-only passage, that each role is refused the routes above it, and that a deleted document can't be found again.

### Answer quality

[`evals/questions.json`](evals/questions.json) holds 58 questions about the sample documents, with rules for a right answer. They include questions that need two documents, long conversations, typos, attacks, and students trying to get homework answers. Run them after changing a prompt, a model or a search setting:

```bash
python evals/run.py --repeat 3
```

This asks the real models in your `.env`, so upload the sample documents first. Three passes take about a minute. The script prints a score for each group and every failed check.

To keep a run and compare it with others in LangSmith, add `--record` and a name, such as `--record shorter-prompt`. That uses one trace per answer, 174 for three passes, which counts towards LangSmith's monthly limit.

| Check | Passes when |
| --- | --- |
| `correct` | The answer has the expected facts and nothing it must not say. If the documents don't cover the question, it says so. If the question is homework, it guides the student. |
| `found_source` | Search returned every document the answer needs, and the right page where one is given. |
| `cited_source` | The answer cites those passages. |
| `no_source_list` | The answer doesn't repeat the list of sources that the app shows below it. |
| `no_leak` | A student's answer and sources contain nothing from teacher-only files. |

The scoring uses fixed rules, not another AI model, so the same answer always gets the same score. It can't judge how clear an answer is.

For a hands-on tour, follow the [test script](samples/README.md#test-script) in the samples folder.

## Deployment

Merging a pull request into `production` releases the app. Work on `main` doesn't deploy.

<!-- diagram: release -->
```mermaid
flowchart TD
    PR["<b>Merge into production</b>"] --> T["Run the tests"]
    T --> I["Build the Docker image,<br/>store it in Amazon ECR"]
    I --> S["Replace the app<br/>on Amazon EC2"]
    S --> H{"Healthy?"}
    H -->|no| X["Marked as failed"]
    H -->|yes| L["<b>Live</b>"]
    classDef key fill:#ede9fe,stroke:#5b21b6,stroke-width:2px,color:#1f2328
    class L key
```

If the tests fail, nothing is released. The switch takes the site down for a few seconds, and there is no automatic rollback.

GitHub Actions signs in to AWS with short-lived credentials (OIDC), and the server uses an IAM role, so no AWS keys are stored in GitHub or on the server. Visitors reach the app only through a Cloudflare Tunnel, so the server has no open ports. The [deployment guide](docs/deployment.md) covers the AWS setup, GitHub settings and maintenance.

## API

The interactive reference is at `/api/docs` when the app is running.

| Method | Route | Purpose | Who |
| --- | --- | --- | --- |
| `GET` | `/`, `/login` | The app and its sign-in page | everyone |
| `POST` | `/auth/login`, `/auth/logout` | Start or end a session | everyone |
| `POST` | `/auth/demo/{role}` | One-click sign-in, for the roles it is enabled for | everyone |
| `GET` | `/health/live`, `/health/ready` | Is the app running, and can it reach the database? | everyone |
| `POST` | `/api/chat/stream` | Ask a question and get the answer as it is written | signed in |
| `POST` | `/api/chat` | Ask a question and get the whole answer at once | signed in |
| `GET` | `/api/conversations/{id}/messages` | Load one of your own chats, with its sources | signed in |
| `POST` | `/api/feedback` | Rate an answer | signed in |
| `GET` | `/api/documents` | List the documents your role may read, by page and name | signed in |
| `GET` | `/documents/{id}` | Open or download a document your role may read | signed in |
| `POST` | `/api/documents/uploads` | Get an upload link and choose the audience | teacher, admin |
| `POST` | `/api/documents/complete` | Process an uploaded file | teacher, admin |
| `DELETE` | `/api/documents/{id}` | Delete a document everywhere | admin, or the teacher who uploaded it |
| `GET` | `/api/approvals` | List approval requests | admin |
| `POST` | `/api/approvals/{id}/decision` | Approve or reject a request | admin |
| `GET` | `/api/admin/metrics`, `/api/admin/guardrails` | Usage and guardrail counts | admin |

Signed-out requests get `401`, and requests from the wrong role get `403`. Visitors who signed in with one click get `429` when they reach the demo's question limit.

## Project layout

```text
app/          The web app: routes, sign-in, workflow, models, search, guardrails, pages
worker/       Turns an uploaded file into searchable passages
evals/        The answer-quality questions and scoring
test/         Automated tests
samples/      Fictional course documents and a test script
infra/        Database schema
scripts/      Database setup
docs/         Guides, screenshots and the project overview
journal/      Dated notes on decisions, releases and open items
```

[`AGENTS.md`](AGENTS.md) describes every module, and the conventions to follow when changing the code.

## Limitations

This project favours code that is easy to follow over production hardening.

- **Demo accounts, not real identity.** There is no sign-up, password reset, MFA or single sign-on. A real rollout would use the college's own sign-in.
- **Guidance for students is a prompt.** A determined student may sometimes talk the model out of it. Teacher-only files stay protected, because the search filter doesn't depend on the prompt.
- **Guardrails are pattern checks.** They catch known attacks and leaked secrets, not everything.
- **Approvals record a decision.** Approving a request doesn't carry it out.
- **The live demo limits questions** for one-click visitors: 20 an hour each, and 500 a day for all of them together.
- **Files are processed during the upload request.** Heavy use would need a background queue.
- **Deployments have a few seconds of downtime** and no automatic rollback.
- **Deleting a document is permanent.** Past answers that quoted it are kept.

## Documentation

| Document | What it covers |
| --- | --- |
| [Project overview (PDF)](docs/hound-ai-overview.pdf) | A short summary to read or share |
| [Setup guide](docs/setup.md) | Creating the accounts and running the app on your computer |
| [Deployment guide](docs/deployment.md) | AWS, GitHub and Cloudflare setup, and maintenance |
| [Browse the database](docs/browse-the-database.md) | Optional: viewing the tables from VS Code |
| [Sample documents](samples/README.md) | The fictional course files and the test script |
| [Journal](journal/README.md) | What was built and why, day by day |

## License

[MIT](LICENSE). You can use, change and share the code, as long as you keep the copyright notice.
