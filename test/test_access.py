"""Role-based access tests. No cloud calls: Pinecone, Bedrock, Gemini and Postgres are stubbed.

The fake Pinecone index applies the real metadata filter that app.vector.search sends,
so these tests prove that a student's search can never return a teacher-only chunk.
"""
import os
os.environ.update(SESSION_SECRET='test-session-secret', LANGSMITH_TRACING='false', TENANT_ID='college',
                  CHAT_PROVIDER='bedrock', EMBED_PROVIDER='bedrock', GEMINI_API_KEY='')  # ignore the local .env

import json
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
import app.auth as auth
import app.aws as aws
import app.gemini as gemini
import app.llm as llm
import app.memory as memory
import app.vector as vector
from app.auth import AUDIENCES, Principal, hash_password
from app.config import settings
from app.graph import chat

# --- Fake Pinecone: two chunks, one per audience --------------------------------------
CHUNKS = [
    {'id': 'key:1:0', 'metadata': {'document_id': 'key', 'title': 'Midterm answer key', 'page': 1,
        'text': 'Question 3 answer: 4.2 m/s2.', 'owner_sub': 'teacher', 'allowed_groups': AUDIENCES['teachers']}},
    {'id': 'notes:1:0', 'metadata': {'document_id': 'notes', 'title': 'Lecture 5 notes', 'page': 2,
        'text': "Newton's second law: F = ma.", 'owner_sub': 'teacher', 'allowed_groups': AUDIENCES['everyone']}},
]


def passes(meta, f):
    """Evaluate the subset of Pinecone filter syntax that app.vector.search uses."""
    if '$or' in f: return any(passes(meta, sub) for sub in f['$or'])
    (field, cond), = f.items()
    value = meta.get(field)
    values = value if isinstance(value, list) else [value]
    if '$in' in cond: return any(v in cond['$in'] for v in values)
    if '$eq' in cond: return value == cond['$eq']
    raise AssertionError(f'unsupported filter {f}')


class FakeIndex:
    chunks = CHUNKS

    def query(self, vector, top_k, include_metadata, namespace, filter):
        self.namespace, self.filter = namespace, filter
        return SimpleNamespace(matches=[SimpleNamespace(id=c['id'], score=0.9, metadata=c['metadata'])
                                        for c in self.chunks if passes(c['metadata'], filter)])


class FakeBedrock:
    def invoke_model(self, **kw):
        self.embed_body = json.loads(kw['body'])
        vector = [0.1] * 1024  # answers in both the Cohere and the Titan response shape
        return {'body': SimpleNamespace(read=lambda: json.dumps({'embeddings': [vector], 'embedding': vector}).encode())}

    def converse(self, **kw):
        self.system = kw['system'][0]['text']
        return {'output': {'message': {'content': [{'text': 'Answer [1].'}]}},
                'usage': {'inputTokens': 1, 'outputTokens': 1, 'totalTokens': 2}}


@pytest.fixture
def cloud(monkeypatch):
    index, bedrock = FakeIndex(), FakeBedrock()
    monkeypatch.setattr(vector, 'index', lambda: index)
    monkeypatch.setattr(aws, 'client', lambda service: bedrock)
    return SimpleNamespace(index=index, bedrock=bedrock)


def person(role): return Principal(subject=role, name=role.title(), role=role, tenant='college')


# --- Retrieval: the core guarantee ------------------------------------------------------
def test_student_never_retrieves_teacher_only_documents(cloud):
    out = chat(person('student'), 'What are the answers to the midterm?')
    titles = [s['title'] for s in out['sources']]
    assert 'Midterm answer key' not in titles
    assert titles == ['Lecture 5 notes']
    assert cloud.index.filter['$or'][0] == {'allowed_groups': {'$in': ['student']}}
    assert cloud.index.namespace == 'tenant-college'


def test_teacher_retrieves_both_audiences(cloud):
    titles = {s['title'] for s in chat(person('teacher'), 'What are the answers to the midterm?')['sources']}
    assert titles == {'Midterm answer key', 'Lecture 5 notes'}


def test_student_with_only_teacher_material_gets_no_evidence(cloud):
    cloud.index.chunks = [CHUNKS[0]]  # only the answer key exists
    out = chat(person('student'), 'Give me the midterm answer key')
    assert out['status'] == 'no_evidence' and out['sources'] == []


def test_role_specific_prompts(cloud):
    chat(person('student'), 'Explain the second law')
    assert 'tutor' in cloud.bedrock.system and 'do not give final answers' in cloud.bedrock.system
    chat(person('teacher'), 'Explain the second law')
    assert 'Answer directly' in cloud.bedrock.system


def test_audiences_map_to_allowed_groups():
    assert 'student' in AUDIENCES['everyone']
    assert 'student' not in AUDIENCES['teachers']


# --- Sign-in and route permissions -------------------------------------------------------
PASSWORD = 'correct-horse-battery'
USERS = {r: {'username': r, 'display_name': f'Demo {r.title()}', 'role': r, 'tenant_id': 'college',
             'password_hash': hash_password(PASSWORD)} for r in ('admin', 'teacher', 'student')}


class FakeConn:
    def __init__(self): self.calls = []
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        row = USERS.get(params[0]) if 'FROM users' in sql else None
        return SimpleNamespace(fetchone=lambda: row, fetchall=lambda: [])


@pytest.fixture
def client(monkeypatch):
    conn = FakeConn()
    monkeypatch.setattr(auth, 'connection', lambda: conn)
    from app.main import app
    return TestClient(app)


def sign_in(client, username, password=PASSWORD):
    return client.post('/auth/login', json={'username': username, 'password': password})


def test_password_hashing():
    stored = hash_password('secret-1')
    assert stored.startswith('scrypt$') and 'secret-1' not in stored
    assert auth.verify_password('secret-1', stored)
    assert not auth.verify_password('secret-2', stored)


def test_wrong_password_and_unknown_user_are_rejected_the_same_way(client):
    bad_pw, unknown = sign_in(client, 'student', 'nope'), sign_in(client, 'nobody', 'nope')
    assert bad_pw.status_code == unknown.status_code == 401
    assert bad_pw.json() == unknown.json()


def test_signed_out_requests_are_refused(client):
    assert client.get('/api/documents').status_code == 401
    home = client.get('/', follow_redirects=False)
    assert home.status_code == 303 and home.headers['location'] == '/login'


@pytest.mark.parametrize('role,method,path,expected', [
    ('student', 'post', '/api/documents/uploads', 403),
    ('student', 'post', '/api/documents/complete', 403),
    ('student', 'get', '/api/approvals', 403),
    ('student', 'get', '/api/admin/metrics', 403),
    ('teacher', 'get', '/api/approvals', 403),
    ('teacher', 'get', '/api/admin/guardrails', 403),
])
def test_role_permissions(client, role, method, path, expected):
    assert sign_in(client, role).status_code == 200
    body = {'filename': 'x.pdf'} if 'uploads' in path else {'document_id': '00000000-0000-0000-0000-000000000000'}
    res = client.post(path, json=body) if method == 'post' else client.get(path)
    assert res.status_code == expected


def test_demo_login_is_off_by_default(client, monkeypatch):
    monkeypatch.setattr(settings(), 'demo_login', False)
    assert client.post('/auth/demo/admin').status_code == 404
    assert client.get('/api/documents').status_code == 401


def test_demo_login_signs_in_with_that_role_only(client, monkeypatch):
    monkeypatch.setattr(settings(), 'demo_login', True)
    assert client.post('/auth/demo/student').json() == {'name': 'Demo Student', 'role': 'student'}
    assert client.get('/api/approvals').status_code == 403
    assert client.post('/auth/demo/superuser').status_code == 422


def test_demo_login_roles_allow_only_the_listed_roles(client, monkeypatch):
    monkeypatch.setattr(settings(), 'demo_login', False)
    monkeypatch.setattr(settings(), 'demo_login_roles', 'student, Teacher,superuser')
    assert auth.demo_roles() == {'student', 'teacher'}
    assert client.post('/auth/demo/admin').status_code == 404
    assert client.get('/api/documents').status_code == 401
    assert client.post('/auth/demo/teacher').json() == {'name': 'Demo Teacher', 'role': 'teacher'}
    assert client.get('/api/approvals').status_code == 403


def test_login_page_marks_one_click_buttons(client, monkeypatch):
    monkeypatch.setattr(settings(), 'demo_login', False)
    monkeypatch.setattr(settings(), 'demo_login_roles', 'student,teacher')
    page = client.get('/login').text
    assert 'data-user="student" data-one-click="true"' in page
    assert 'data-user="teacher" data-one-click="true"' in page
    assert 'data-user="admin" data-one-click="false"' in page
    monkeypatch.setattr(settings(), 'demo_login_roles', '')
    assert 'data-one-click="true"' not in client.get('/login').text


def test_sign_out_ends_the_session(client):
    sign_in(client, 'teacher')
    client.post('/auth/logout')
    assert client.get('/api/documents').status_code == 401


def test_chat_history_is_scoped_to_the_user(monkeypatch):
    conn = FakeConn()
    monkeypatch.setattr(memory, 'connection', lambda: conn)
    memory.history('college', 'student', '00000000-0000-0000-0000-000000000000')
    sql, params = conn.calls[0]
    assert 'user_sub=%s' in sql and params[:2] == ('college', 'student')


def test_cohere_embeds_questions_and_documents_differently(cloud, monkeypatch):
    monkeypatch.setattr(aws.settings(), 'bedrock_embed_model', 'cohere.embed-multilingual-v3')
    assert len(aws.embed('What is a linked list?', 'query')) == 1024
    assert cloud.bedrock.embed_body['input_type'] == 'search_query'
    aws.embed('A linked list stores nodes that point to the next node.')
    assert cloud.bedrock.embed_body['input_type'] == 'search_document'


# --- Switching providers: Gemini follows the same rules ---------------------------------
class FakeGemini:
    def __init__(self):
        self.models = self

    def embed_content(self, model, contents, config):
        self.task_type = config.task_type
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * config.output_dimensionality)])

    def generate_content(self, model, contents, config):
        self.system = config.system_instruction
        return SimpleNamespace(text='Answer [1].', usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1))


@pytest.fixture
def on_gemini(cloud, monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(gemini, 'client', lambda: fake)
    monkeypatch.setattr(aws, 'client', lambda service: pytest.fail('Bedrock must not be called'))
    monkeypatch.setattr(settings(), 'chat_provider', 'gemini')
    monkeypatch.setattr(settings(), 'embed_provider', 'gemini')
    return SimpleNamespace(index=cloud.index, gemini=fake)


def test_gemini_keeps_role_filter_and_its_own_namespace(on_gemini):
    out = chat(person('student'), 'What are the answers to the midterm?')
    assert [s['title'] for s in out['sources']] == ['Lecture 5 notes']
    assert on_gemini.index.filter['$or'][0] == {'allowed_groups': {'$in': ['student']}}
    assert on_gemini.index.namespace == 'tenant-college-gemini'
    assert 'tutor' in on_gemini.gemini.system


def test_gemini_embeds_questions_and_documents_differently(on_gemini):
    assert len(llm.embed('What is a linked list?', 'query')) == 1024
    assert on_gemini.gemini.task_type == 'RETRIEVAL_QUERY'
    llm.embed('A linked list stores nodes that point to the next node.')
    assert on_gemini.gemini.task_type == 'RETRIEVAL_DOCUMENT'


def test_chat_and_embeddings_switch_independently(cloud, monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(gemini, 'client', lambda: fake)
    monkeypatch.setattr(settings(), 'chat_provider', 'gemini')  # embeddings stay on Bedrock
    chat(person('teacher'), 'Explain the second law')
    assert cloud.index.namespace == 'tenant-college' and 'Answer directly' in fake.system


# --- Ingestion: Word tables and clear upload errors --------------------------------------
def test_word_tables_are_read_in_document_order():
    import io, docx
    from worker.ingest import parse
    d = docx.Document()
    d.add_paragraph('Before the table')
    table = d.add_table(rows=2, cols=2)
    for r, row in enumerate([('Criterion', 'Marks'), ('Edge cases', '10')]):
        for c, text in enumerate(row): table.cell(r, c).text = text
    d.add_paragraph('After the table')
    buf = io.BytesIO(); d.save(buf)
    assert parse(buf.getvalue(), '.docx')[0][1].split('\n') == [
        'Before the table', 'Criterion | Marks', 'Edge cases | 10', 'After the table']


@pytest.mark.parametrize('error,status,shown', [
    ('file', 422, 'No text could be extracted'),
    ('internal', 502, 'Check server logs'),
])
def test_upload_errors_explain_file_problems_but_hide_internal_ones(client, monkeypatch, error, status, shown):
    import app.main as main
    from worker.ingest import IngestError
    class DocConn(FakeConn):  # the document row the complete endpoint looks up
        def execute(self, sql, params=()):
            return SimpleNamespace(fetchone=lambda: {'s3_key': 'tenants/college/incoming/x/v1.pdf', 'status': 'pending'})
    monkeypatch.setattr(main, 'connection', lambda: DocConn())
    def fail(key):
        raise IngestError('No text could be extracted. Scanned PDFs need OCR first.') if error == 'file' \
            else RuntimeError('pinecone host and key details')
    monkeypatch.setattr(main, 'process_s3_key', fail)
    sign_in(client, 'teacher')
    res = client.post('/api/documents/complete', json={'document_id': '00000000-0000-0000-0000-000000000000'})
    assert res.status_code == status and shown in res.json()['detail']
    assert 'pinecone' not in res.json()['detail']
