# Deployment guide

How Hound-AI is hosted at <https://hound.nivash.xyz>, and how to set up your own copy. For how a release flows from a merge to the live site, see [Deployment](../README.md#deployment) in the README.

## What runs where

| Part | Where | Notes |
| --- | --- | --- |
| App | Docker container `hound-ai` on Amazon EC2, Singapore | Listens on port 8000, on the server only |
| Public address | Docker container `hound-tunnel`, next to the app | Connects out to Cloudflare, so the server needs no open ports |
| Deploy job | GitHub runner installed on the same server | Label `hound-ai-ec2` |
| Images | Amazon ECR repository `hound-ai` | Tagged with the commit, last 5 kept |
| Files | Private Amazon S3 bucket, Singapore | |
| Database | Neon PostgreSQL | |
| Search | Pinecone, `us-east-1` | The free plan's region |

## Set up AWS

No AWS keys are stored in GitHub or on the server.

1. **Image repository.** Create a private ECR repository named `hound-ai`, with immutable tags and a rule that keeps the last 5 images.
2. **Role for GitHub** (`hound-ai-github-deploy`). GitHub Actions uses it through OpenID Connect. Let it push to the `hound-ai` repository only, and trust only this project's `production` environment. To see the exact subject to trust, run `gh api repos/<owner>/Hound-AI/actions/oidc/customization/sub`.
3. **Role for the server** (`hound-ai-ec2`). It may pull the image, read, write and delete files under `tenants/` in the bucket, call the chosen Bedrock models, and be managed by Systems Manager.
4. **Server.** The live site uses a `t3.small` with Amazon Linux 2023, a 20 GB encrypted disk, 1 GB of swap, Docker and an Elastic IP. Attach the server role. Set the metadata service to IMDSv2 with a hop limit of 2, so the container can use the role. There is no SSH: connect with Session Manager.
5. **Runner.** Install the GitHub Actions runner as a service, under its own user in the `docker` group, with the label `hound-ai-ec2`.
6. **Uploads.** Add the site's address to the bucket's CORS rule.

## Set up GitHub

Create an environment named `production`, and restrict it to the `production` branch. Protect that branch so that changes arrive only through pull requests. If the repository is public, also require approval for workflows from outside contributors, because the deploy job runs on your server.

**Variables** (Settings → Secrets and variables → Actions → Variables):

| Name | Value |
| --- | --- |
| `AWS_DEPLOY_ROLE_ARN` | The ARN of the GitHub role |
| `AWS_REGION` | `ap-southeast-1` |
| `ECR_REPOSITORY_NAME` | `hound-ai` |
| `CHAT_PROVIDER`, `EMBED_PROVIDER` | `gemini` or `bedrock` |
| `GEMINI_CHAT_MODEL`, `GEMINI_EMBED_MODEL`, `GEMINI_THINKING_LEVEL` | Optional. Defaults: `gemini-3.5-flash-lite`, `gemini-embedding-2`, `low` |
| `TUNNEL_ONLY` | `true` once the site works through the tunnel |

**Secrets** (in the `production` environment):

| Area | Names |
| --- | --- |
| App | `DATABASE_URL`, `SESSION_SECRET`, `HITL_ENABLED`, `MEMORY_TURNS`, `S3_BUCKET` |
| Models | `GEMINI_API_KEY` (only for Gemini), `BEDROCK_EMBED_MODEL`, `BEDROCK_CHAT_MODEL`, `EMBED_DIM` |
| Pinecone | `PINECONE_API_KEY`, `PINECONE_INDEX_NAME`, `PINECONE_CLOUD`, `PINECONE_REGION`, `PINECONE_READY_TIMEOUT` |
| Tracing | `LANGSMITH_API_KEY` |
| Tunnel | `CLOUDFLARE_TUNNEL_TOKEN` |

Use a new `SESSION_SECRET` for the live site, not the one from your computer.

## Set up Cloudflare

1. Add your domain to Cloudflare, and create a tunnel named `hound-ai`.
2. Point its public hostname to `http://hound-ai:8000`. That is the app's name on the server's private Docker network.
3. Store the tunnel's token as the `CLOUDFLARE_TUNNEL_TOKEN` secret. The next deploy starts the tunnel.
4. When the site works over HTTPS, set `TUNNEL_ONLY` to `true`, deploy again, and remove every inbound rule from the server's security group. The app then accepts traffic only through the tunnel, and its cookies work only over HTTPS.

The live site also uses **Always Use HTTPS**, **Bot Fight Mode**, and a rule that blocks an address for 10 seconds after more than 5 sign-in attempts in 10 seconds.

## Protect your AI budget

Anyone can use the one-click demo, and every question costs money. The deploy workflow sets two limits for these visitors:

| Setting | Value | Applies to |
| --- | --- | --- |
| `DEMO_QUESTIONS_PER_HOUR` | 20 | Each visitor, by internet address |
| `DEMO_QUESTIONS_PER_DAY` | 500 | All visitors together |

People who sign in with a password are not limited. To change a limit, edit `.github/workflows/cicd.yaml` and release. The counts start again after each deploy.

These limits work only through the Cloudflare Tunnel, which tells the app each visitor's real address. As a second safeguard, set a budget alert or spending cap with your AI provider.

## Release a new version

1. Merge your work into `main`.
2. Open a pull request from `main` into `production`, and merge it.
3. Follow the run under **Actions** on GitHub.

If the new version needs a database change, apply it before the release. For a new column, run its `ALTER TABLE … IF NOT EXISTS` line from `infra/schema.sql`. Running `scripts/init_db.py` also works, but resets the demo passwords.

A change to `README.md` alone doesn't start a deploy.

## Check a release

```bash
curl --fail https://hound.nivash.xyz/health/live
curl --fail https://hound.nivash.xyz/health/ready
```

`live` means that the app is running. `ready` means that it can also reach the database. For more detail, connect to the server and read the logs:

```bash
docker logs --tail 100 hound-ai
```

## Go back to an earlier version

There is no automatic rollback. Revert the change on `main`, then release again.

## Rotate the Cloudflare Tunnel token

Anyone with the tunnel token can run a connector for `hound.nivash.xyz` and receive its traffic. Rotate it if it is ever pasted, shared or stored somewhere it shouldn't be, and as routine hygiene. The token lives only in the GitHub `production` secret `CLOUDFLARE_TUNNEL_TOKEN`; the deploy job passes it to the `hound-tunnel` container, which is the tunnel's only replica.

1. **Rotate in Cloudflare.** Go to Networking → Tunnels → `hound-ai` → Overview → **Tunnel token** card → **Rotate token**.
   - If the token may have leaked, tick **Also disconnect existing replicas**. This drops every connector, including any started by someone else with the old token, and the site is down until step 3 finishes (a few minutes).
   - For routine rotation leave it unticked. Running connectors stay connected; the old token just can't open new connections.
   - Confirm with **Rotate token**, then copy the new token from the dialog. Copy it in your own browser; never paste it into chat, notes, code or commit messages.
2. **Store it in GitHub straight from the clipboard**, so the value is never shown. This keeps only the token if you copied a whole `cloudflared … --token <token>` command, then clears the clipboard:

   ```bash
   pbpaste | sed -E 's/.*--token[[:space:]]+([^[:space:]]+).*/\1/' | gh secret set CLOUDFLARE_TUNNEL_TOKEN --env production --repo nivashs/Hound-AI && pbcopy < /dev/null && echo "Tunnel token stored in GitHub"
   ```

3. **Restart the tunnel with the new token** by re-running only the deploy job of the latest production run. It replaces both containers, so expect a short outage. Don't start a new run: image tags are immutable, so rebuilding the same commit fails.

   ```bash
   RUN=$(gh run list --repo nivashs/Hound-AI --branch production --limit 1 --json databaseId -q '.[0].databaseId')
   JOB=$(gh run view "$RUN" --repo nivashs/Hound-AI --json jobs -q '.jobs[] | select(.name=="Continuous Deployment") | .databaseId')
   gh run rerun "$RUN" --repo nivashs/Hound-AI --job "$JOB" && gh run watch "$RUN" --repo nivashs/Hound-AI --exit-status
   ```

4. **Verify.**
   - `curl -s https://hound.nivash.xyz/health/ready` returns 200.
   - The tunnel's page in Cloudflare shows the tunnel **Healthy** with exactly **1** replica, connecting from the server's Elastic IP. If you rotated without disconnecting, an extra replica means someone else holds the old token: rotate again with **Also disconnect existing replicas** ticked.
5. **Delete every old copy** of the token (notes, shell history, files). It no longer opens new connections, but there is no reason to keep it.

Never run the `docker run … cloudflared … --token` command Cloudflare shows on your own machine: it adds a second replica that receives part of the traffic and fails, because `hound-ai:8000` exists only on the server.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| The deploy job stays queued | The runner on the server is running, and has the label `hound-ai-ec2` |
| GitHub can't sign in to AWS | The role's trust policy, and whether the repository or environment was renamed |
| The server can't pull the image | The server role's ECR permissions, and the region |
| The build fails because the tag already exists | That commit was already built. Re-run only the failed job, or release a new commit |
| The container stops at once | `docker logs hound-ai`. A missing setting is the usual cause |
| The site is down, but the app is healthy | The `hound-tunnel` container, and the tunnel's status in Cloudflare |
