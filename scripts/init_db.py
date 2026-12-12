"""Initialize Hound-AI tables in Neon PostgreSQL from infra/schema.sql.

Usage (from project root): python scripts/init_db.py
Safe to rerun: the supplied schema uses CREATE ... IF NOT EXISTS.
If DEMO_PASSWORD is set in .env, it also seeds (or resets) the admin, teacher and student accounts.
"""
from pathlib import Path
import sys

import psycopg
from dotenv import load_dotenv
import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env')
SCHEMA = ROOT / 'infra' / 'schema.sql'
REQUIRED = ('documents', 'feedback', 'audit_events', 'approvals', 'chat_messages', 'users')
DEMO_USERS = (('admin', 'Demo Admin', 'admin'), ('teacher', 'Demo Teacher', 'teacher'), ('student', 'Demo Student', 'student'))


def seed_users(conn):
    from app.auth import hash_password
    password = os.getenv('DEMO_PASSWORD', '').strip()
    if not password:
        print('Skipped demo accounts: set DEMO_PASSWORD in .env to create admin, teacher and student.')
        return
    tenant = os.getenv('TENANT_ID', 'college').strip() or 'college'
    with conn.transaction():
        for username, name, role in DEMO_USERS:
            conn.execute('''INSERT INTO users(username,display_name,role,password_hash,tenant_id) VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (username) DO UPDATE SET display_name=EXCLUDED.display_name, role=EXCLUDED.role,
                password_hash=EXCLUDED.password_hash, tenant_id=EXCLUDED.tenant_id''',
                (username, name, role, hash_password(password), tenant))
    print('Demo accounts ready: admin, teacher, student (password: DEMO_PASSWORD from .env).')


def main():
    url = os.getenv('DATABASE_URL', '').strip()
    if not url or 'YOUR_' in url or 'USERNAME:' in url:
        print('ERROR: Set a real DATABASE_URL in the project .env file.')
        return 1
    if not SCHEMA.is_file():
        print(f'ERROR: Schema not found: {SCHEMA}')
        return 1
    print('Connecting to Neon PostgreSQL (credentials hidden)...')
    try:
        with psycopg.connect(url, connect_timeout=15) as conn:
            # Execute as one transaction: either the schema succeeds or it rolls back.
            with conn.transaction():
                conn.execute(SCHEMA.read_text(encoding='utf-8'))
            with conn.cursor() as cur:
                cur.execute('SELECT current_database()')
                dbname = cur.fetchone()[0]
                cur.execute('SELECT to_regclass(%s)', ('public.chat_messages',))
                if cur.fetchone()[0] is None:
                    raise RuntimeError('chat_messages table was not created')
                for table in REQUIRED:
                    cur.execute('SELECT to_regclass(%s)', (f'public.{table}',))
                    if cur.fetchone()[0] is None:
                        raise RuntimeError(f'Missing table: {table}')
            seed_users(conn)
        print(f'SUCCESS: Database {dbname!r} initialized; verified {len(REQUIRED)} tables.')
        print('You can safely rerun this script. Existing rows are preserved.')
        return 0
    except Exception as exc:
        print(f'ERROR: Database initialization failed: {type(exc).__name__}: {exc}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
