# Setup guide

This guide takes you from nothing to Hound-AI running on your computer. Allow about an hour, mostly for creating accounts.

You need Python 3.11 or newer, and these accounts:

| Account | Used for | Cost |
| --- | --- | --- |
| [AWS](https://console.aws.amazon.com/) | Storing files in S3, and Bedrock models if you choose them | Pay as you go |
| [Google AI Studio](https://aistudio.google.com/) | Gemini models, if you choose them | Free tier available |
| [Pinecone](https://app.pinecone.io/) | Search | Free plan is enough |
| [Neon](https://console.neon.tech/) | PostgreSQL database | Free plan is enough |
| [LangSmith](https://smith.langchain.com/) | Tracing (optional) | Free plan is enough |

You collect values as you go, and put them in a file called `.env`. That file holds passwords and keys: never commit it or share it.

## 1. Install the project

```bash
git clone https://github.com/nivashs/Hound-AI.git
cd Hound-AI
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

## 2. Create the S3 bucket

1. In the AWS console, open **S3** and choose **Create bucket**.
2. Pick a unique name and a region. The project uses Singapore (`ap-southeast-1`).
3. Leave **Block all public access** on.
4. Open the bucket, then **Permissions → Cross-origin resource sharing (CORS) → Edit**, and paste:

```json
[
  {
    "AllowedHeaders": ["*"],
    "AllowedMethods": ["PUT"],
    "AllowedOrigins": ["http://127.0.0.1:8000", "http://localhost:8000"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3000
  }
]
```

This lets your browser upload files straight to S3. Without it, uploads fail with "Failed to fetch". If you open the app at another address, add that address to `AllowedOrigins`.

## 3. Create an AWS user for the app

1. In **IAM → Users**, create a user for this app only.
2. Allow it `s3:PutObject`, `s3:GetObject` and `s3:DeleteObject` on `arn:aws:s3:::YOUR_BUCKET/tenants/*`. For Bedrock, also allow `bedrock:InvokeModel` on the models you use.
3. Under **Security credentials**, create an access key.

In `.env`, set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION` and `S3_BUCKET`.

## 4. Choose the AI models

Two settings decide which service writes the answers (`CHAT_PROVIDER`) and which one powers the search (`EMBED_PROVIDER`). Each can be `gemini` or `bedrock`.

**Gemini** is the quickest to set up. Create an API key in [Google AI Studio](https://aistudio.google.com/apikey), then set:

```dotenv
CHAT_PROVIDER=gemini
EMBED_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

On the free tier, Google may use what you send to improve its products. Use a paid key for real student data.

**Bedrock** keeps the models inside your AWS account. The defaults work in Singapore: Cohere Embed Multilingual v3 for search, and Nova Lite for answers. Two things to know:

- Cohere is sold through AWS Marketplace, so an administrator must make the first call to it. After that, the app's user can call it.
- A new AWS account can't use Bedrock until AWS has verified it.

If you change `EMBED_PROVIDER` later, upload your documents again. Vectors from different models can't be compared.

## 5. Set up Pinecone

Create an API key and set `PINECONE_API_KEY`. Don't create an index: the app creates `hound-ai-index` when it first needs it.

## 6. Set up the database

1. In Neon, create a project in the region closest to you.
2. Choose **Connect**, and copy the connection string into `DATABASE_URL`. Keep `?sslmode=require` at the end.

On the free plan, an unused database goes to sleep. The first request after a break can take a few seconds.

## 7. Set up tracing (optional)

Create an API key in LangSmith and set `LANGSMITH_API_KEY`. `LANGSMITH_ENDPOINT` must match the region of your account. The default is Asia Pacific.

To turn tracing off, set `LANGSMITH_TRACING=false`.

## 8. Set the sign-in values

| Setting | Value |
| --- | --- |
| `SESSION_SECRET` | A long random string that signs the login cookie. The app won't start without it. |
| `DEMO_PASSWORD` | The password for the three demo accounts. |
| `DEMO_LOGIN_ROLES` | Optional. Roles that can sign in with one click, such as `student,teacher`. |
| `DEMO_QUESTIONS_PER_HOUR`, `DEMO_QUESTIONS_PER_DAY` | Optional. How many questions one-click visitors may ask: each visitor per hour, and all of them per day. 0 means no limit. |

Generate the secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 9. Create the tables and accounts

```bash
python scripts/init_db.py
```

This creates the tables and the `admin`, `teacher` and `student` accounts. You can run it again safely. It keeps your data, but resets the three passwords to `DEMO_PASSWORD`.

## 10. Run the app

```bash
python -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000> and sign in as `teacher`. To check the connection to the database, open <http://127.0.0.1:8000/health/ready>.

## 11. Try it out

1. As `teacher`, open **Documents** and upload the files in [`samples/everyone`](../samples/everyone) for **Everyone**.
2. Upload the files in [`samples/teachers-only`](../samples/teachers-only) as **Teachers only**.
3. Ask "What's the answer to question 3 on lab worksheet 3?" You get the answer, 10.
4. Sign out, sign in as `student` and ask the same question. You get guidance, not the answer.

The [test script](../samples/README.md#test-script) has more questions to try.

## Run it with Docker

```bash
docker build -t hound-ai:local .
docker run --rm --env-file .env -p 8000:8000 hound-ai:local
```

Docker reads `.env` literally, so write each line as `NAME=value`, with no spaces around `=` and no quotes.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| An upload says "Failed to fetch" | The CORS rule in step 2, and that it lists the exact address in your browser |
| An upload says no text could be extracted | The PDF is a scan. Use one with selectable text |
| `No module named app` | Run the command from the project's main folder |
| The app stops with "SESSION_SECRET is missing" | Step 8 |
| The database is unavailable | `DATABASE_URL`, including `?sslmode=require` |
| Pinecone errors | The API key, and that your plan allows another index |
| Bedrock errors | The region, the user's permissions, and that AWS has verified your account |
| No traces in LangSmith | The API key, and that `LANGSMITH_ENDPOINT` matches your region |
