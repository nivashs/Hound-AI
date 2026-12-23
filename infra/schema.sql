CREATE TABLE IF NOT EXISTS documents (
 id uuid PRIMARY KEY, tenant_id text NOT NULL, title text NOT NULL, owner_sub text NOT NULL,
 allowed_groups text[] NOT NULL, s3_key text NOT NULL UNIQUE,
 status text NOT NULL CHECK(status IN ('pending','processing','ready','failed','retired')),
 current_version integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS documents_acl_idx ON documents(tenant_id,status);
CREATE TABLE IF NOT EXISTS feedback (
 id bigserial PRIMARY KEY, tenant_id text NOT NULL, actor text NOT NULL,
 rating integer NOT NULL CHECK(rating BETWEEN -1 AND 1), note text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS audit_events (
 id bigserial PRIMARY KEY, actor text NOT NULL, tenant_id text NOT NULL,
 action text NOT NULL, detail jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_tenant_time ON audit_events(tenant_id,created_at DESC);

CREATE TABLE IF NOT EXISTS approvals (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id text NOT NULL,
 requester text NOT NULL, question text NOT NULL, status text NOT NULL DEFAULT 'pending',
 reviewer text, created_at timestamptz NOT NULL DEFAULT now(), reviewed_at timestamptz
);
CREATE INDEX IF NOT EXISTS approvals_tenant_idx ON approvals(tenant_id,status);

-- Persistent short-term conversation memory, private to each user.
CREATE TABLE IF NOT EXISTS chat_messages (
 id bigserial PRIMARY KEY,
 tenant_id text NOT NULL,
 conversation_id uuid NOT NULL,
 role text NOT NULL CHECK(role IN ('user','assistant')),
 content text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chat_messages_session_idx ON chat_messages(tenant_id,conversation_id,id DESC);
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS user_sub text;
-- The sources shown with an answer. Read them through memory.list_messages, which checks access.
-- json, not jsonb: jsonb rejects the null characters that some PDFs contain.
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS sources json NOT NULL DEFAULT '[]';
CREATE INDEX IF NOT EXISTS chat_messages_user_idx ON chat_messages(tenant_id,user_sub,conversation_id,id DESC);

-- Demo accounts (admin, teacher, student). Passwords are scrypt hashes, never plain text.
CREATE TABLE IF NOT EXISTS users (
 username text PRIMARY KEY, display_name text NOT NULL,
 role text NOT NULL CHECK(role IN ('admin','teacher','student')),
 password_hash text NOT NULL, tenant_id text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
