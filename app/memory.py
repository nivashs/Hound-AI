import json
import uuid
from app.db import connection
from app.config import settings

# Conversations are private: every query filters on the tenant AND the signed-in user.

def history(tenant: str, user: str, conversation_id: uuid.UUID):
    with connection() as conn:
        rows = conn.execute("""SELECT role,content FROM (
            SELECT id,role,content,created_at FROM chat_messages
            WHERE tenant_id=%s AND user_sub=%s AND conversation_id=%s ORDER BY id DESC LIMIT %s
        ) recent ORDER BY id ASC""", (tenant,user,conversation_id,settings().memory_turns*2)).fetchall()
    return rows

def save_turn(tenant: str, user: str, conversation_id: uuid.UUID, question: str, response: str, sources: list):
    with connection() as conn:
        conn.execute("""INSERT INTO chat_messages(tenant_id,user_sub,conversation_id,role,content,sources)
                        VALUES (%s,%s,%s,'user',%s,'[]'),(%s,%s,%s,'assistant',%s,%s)""",
                     (tenant,user,conversation_id,question,tenant,user,conversation_id,response,json.dumps(sources)))

def list_messages(tenant: str, user: str, groups: tuple, conversation_id: uuid.UUID):
    """The latest 100 messages, oldest first. A saved excerpt is only returned while its document still exists and this user may read it."""
    with connection() as conn:
        rows = conn.execute("""SELECT role,content,sources,created_at FROM (
            SELECT id,role,content,sources,created_at FROM chat_messages
            WHERE tenant_id=%s AND user_sub=%s AND conversation_id=%s ORDER BY id DESC LIMIT 100
        ) recent ORDER BY id ASC""",
          (tenant,user,conversation_id)).fetchall()
        sources = [s for row in rows for s in row['sources']]
        readable = {row['id'] for row in conn.execute("""SELECT id::text AS id FROM documents
          WHERE tenant_id=%s AND status='ready' AND (allowed_groups && %s::text[] OR owner_sub=%s) AND id::text=ANY(%s)""",
          (tenant,list(groups),user,list({s['document_id'] for s in sources}))).fetchall()} if sources else set()
    for s in sources:
        if s['document_id'] not in readable: s.update(excerpt='', unavailable=True)
    return rows
