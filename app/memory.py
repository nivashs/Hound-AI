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

def save_turn(tenant: str, user: str, conversation_id: uuid.UUID, question: str, response: str):
    with connection() as conn:
        conn.execute("""INSERT INTO chat_messages(tenant_id,user_sub,conversation_id,role,content)
                        VALUES (%s,%s,%s,'user',%s),(%s,%s,%s,'assistant',%s)""",
                     (tenant,user,conversation_id,question,tenant,user,conversation_id,response))

def list_messages(tenant: str, user: str, conversation_id: uuid.UUID):
    with connection() as conn:
        return conn.execute("""SELECT role,content,created_at FROM chat_messages
          WHERE tenant_id=%s AND user_sub=%s AND conversation_id=%s ORDER BY id ASC LIMIT 100""",
          (tenant,user,conversation_id)).fetchall()
