# Browse the database from VS Code

This optional guide connects the SQLTools extension to Neon, so you can look at Hound-AI's tables: `users`, `documents`, `chat_messages`, `approvals`, `feedback` and `audit_events`. To set up the database itself, see the [setup guide](setup.md#6-set-up-the-database).

The live site and your computer may share one database. Take care when changing data.

## 1. Install the VS Code extensions

1. Open VS Code.
2. Press **Ctrl + Shift + X** (macOS: **Cmd + Shift + X**) to open Extensions.
3. Search for **SQLTools** (publisher: Matheus Teixeira) and install it.
4. Search for **SQLTools PostgreSQL/Cockroach Driver** and install it.
5. Open the **SQLTools** sidebar (database icon).

## 2. Find your connection details in Neon

In the [Neon Console](https://console.neon.tech/), open your project and click **Connect**. The connection string has this shape:

```text
postgresql://ROLE:PASSWORD@HOST/DATABASE?sslmode=require
```

Note the **host** (ends in `.neon.tech`), **database**, **role** (username) and **password**. Do not paste them into files that are committed.

## 3. Create a connection

1. In SQLTools, choose **Add New Connection**.
2. Select **PostgreSQL**.
3. Set the following fields:

| Field | Value |
|---|---|
| Connection name | `Neon PostgreSQL` |
| Connection group | Leave blank (optional) |
| Connect using | `Server and Port` |
| Server Address | Your Neon host, e.g. `ep-example-123456.REGION.aws.neon.tech` |
| Port | `5432` |
| Database | Your Neon database name |
| Username | Your Neon role |
| Use password | **Ask on connect** (recommended) |
| SSL | **Enabled / Required** |

4. Click **Test Connection**, then **Save Connection**.

On Neon's free plan an idle database pauses; the first connection can take a few seconds while it wakes.

Keep this connection in your **user** settings, not a committed `.vscode/settings.json`, so the host and username stay out of the repository.
