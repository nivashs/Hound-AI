"""Demo sign-in for Hound-AI: seeded accounts, hashed passwords, signed session cookie.

Roles: admin, teacher, student. A user's role is their only access group, so the
document ACL (documents.allowed_groups and the Pinecone metadata filter) does the rest.
This is a portfolio demo, not production identity: there is no sign-up, reset or MFA.
"""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from app.config import settings
from app.db import connection, audit

ROLES = ('admin', 'teacher', 'student')
# Which roles may read a document, by the audience chosen at upload.
AUDIENCES = {'everyone': ['admin', 'teacher', 'student'], 'teachers': ['admin', 'teacher']}


@dataclass(frozen=True)
class Principal:
    subject: str
    name: str
    role: str
    tenant: str
    with_password: bool = False  # False for one-click sign-in, which anyone can use

    @property
    def groups(self): return (self.role,)

    @property
    def admin(self): return self.role == 'admin'

    @property
    def may_upload(self) -> bool:
        """Admins, and teachers who used the password: whatever a one-click visitor added, all the others would see."""
        return self.admin or (self.role == 'teacher' and self.with_password)

    def may_delete(self, owner: str) -> bool:
        """Admins may delete any document; teachers their own, but not after one-click sign-in, which visitors share."""
        return self.admin or (self.role == 'teacher' and self.subject == owner and self.with_password)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f'scrypt${salt.hex()}${digest.hex()}'


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split('$')
        if scheme != 'scrypt': return False
        return hmac.compare_digest(hash_password(password, bytes.fromhex(salt)).split('$')[2], digest)
    except ValueError:
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(8))  # equalises timing for unknown usernames


def authenticate(username: str, password: str):
    with connection() as conn:
        user = conn.execute('SELECT username,display_name,role,tenant_id,password_hash FROM users WHERE username=%s',
                            (username,)).fetchone()
    ok = verify_password(password, user['password_hash'] if user else _DUMMY_HASH)
    return user if user and ok else None


def principal(request: Request) -> Principal:
    user = request.session.get('user')
    if not user: raise HTTPException(401, 'Sign in required')
    return Principal(**user)


def require(*roles):
    def check(p: Principal = Depends(principal)) -> Principal:
        if p.role not in roles: raise HTTPException(403, 'Your role cannot do this')
        return p
    return check


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


router = APIRouter()


@router.post('/auth/login')
def login(body: Login, request: Request):
    username = body.username.strip().lower()
    user = authenticate(username, body.password)
    with connection() as conn:
        audit(conn, username, user['tenant_id'] if user else settings().tenant_id,
              'login' if user else 'login_failed', {})
    if not user: raise HTTPException(401, 'Incorrect username or password')
    return start_session(request, user, with_password=True)


def demo_roles() -> set[str]:
    """Roles that may sign in with one click: all of them with DEMO_LOGIN=true, else those in DEMO_LOGIN_ROLES."""
    s = settings()
    if s.demo_login: return set(ROLES)
    return {r.strip().lower() for r in s.demo_login_roles.split(',')} & set(ROLES)


@router.post('/auth/demo/{role}')
def demo_login(role: Literal['admin', 'teacher', 'student'], request: Request):
    """One-click sign-in as a seeded demo account, only for roles in demo_roles() (none by default)."""
    if role not in demo_roles(): raise HTTPException(404, 'Not found')
    with connection() as conn:
        user = conn.execute('SELECT username,display_name,role,tenant_id FROM users WHERE username=%s AND role=%s',
                            (role, role)).fetchone()
        if user: audit(conn, user['username'], user['tenant_id'], 'demo_login', {})
    if not user: raise HTTPException(404, 'Demo account missing; run scripts/init_db.py with DEMO_PASSWORD set')
    return start_session(request, user)


def start_session(request: Request, user, with_password=False):
    request.session.clear()  # never reuse a pre-login session
    request.session['user'] = {'subject': user['username'], 'name': user['display_name'],
                               'role': user['role'], 'tenant': user['tenant_id'], 'with_password': with_password}
    return {'name': user['display_name'], 'role': user['role']}


@router.post('/auth/logout')
def logout(request: Request):
    request.session.clear()
    return {'signed_out': True}
