import logging
import re
import uuid
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Query, Request
from typing import Literal
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from starlette.middleware.sessions import SessionMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager
from app.observability import initialize, conversation, flush
from app.auth import principal, Principal, require, AUDIENCES, demo_roles, router as auth_router
from app.aws import client
from app.config import settings
from app.db import connection, audit
from app.rag import chat
from app.streaming import events
from app.guardrails import check_input, classify_input
from app.limits import asker
from app.memory import history, save_turn, list_messages
from app.vector import delete_document
from app import viewer
from worker.ingest import IngestError, process_s3_key

initialize()
log=logging.getLogger(__name__)


BASE=Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(_app):
    yield
    flush()  # send queued LangSmith traces before the server exits

if not settings().session_secret:
    raise RuntimeError('SESSION_SECRET is missing from .env; it signs the login cookie')
app=FastAPI(title='Hound-AI Campus RAG',docs_url='/api/docs',lifespan=lifespan)
app.add_middleware(SessionMiddleware,secret_key=settings().session_secret,session_cookie='hound_session',
    max_age=settings().session_hours*3600,same_site='lax',https_only=settings().cookie_secure)
app.include_router(auth_router)
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
templates=Jinja2Templates(directory=BASE/'templates')



class Upload(BaseModel):
    filename:str=Field(min_length=1,max_length=180)
    audience:Literal['everyone','teachers']='everyone'  # who may read it; fixed at upload

class Ask(BaseModel):
    question:str=Field(min_length=3,max_length=2000)
    conversation_id:uuid.UUID|None=None

class Feedback(BaseModel):
    document_id:str|None=None
    rating:int=Field(ge=-1,le=1)
    note:str=Field(default='',max_length=500)



@app.get('/',response_class=HTMLResponse)
def home(request:Request):
    user=request.session.get('user')
    if not user: return RedirectResponse('/login',303)
    return templates.TemplateResponse('index.html',{'request':request,'user':user,'can_upload':principal(request).may_upload})

@app.get('/login',response_class=HTMLResponse)
def login_page(request:Request):
    if request.session.get('user'): return RedirectResponse('/',303)
    return templates.TemplateResponse('login.html',{'request':request,'one_click':demo_roles()})



@app.get('/health/live')
def live(): return {'status':'alive'}



@app.get('/health/ready')
def ready():
    try:
        with connection() as conn: conn.execute('SELECT 1').fetchone()
        return {'status':'ready'}
    except Exception as exc:
        raise HTTPException(503,'Database unavailable') from exc



def uploader(p:Principal=Depends(require('teacher','admin'))):
    if not p.may_upload: raise HTTPException(403,'The one-click demo account cannot upload. Sign in with the password to add documents.')
    return p

@app.post('/api/documents/uploads')
def create_upload(body:Upload,p:Principal=Depends(uploader)):
    suffix=Path(body.filename).suffix.lower()
    if suffix not in {'.pdf','.docx','.txt','.md'}:
        raise HTTPException(400,'Allowed types: PDF, DOCX, TXT, MD')
    doc_id=str(uuid.uuid4())
    key=f'tenants/{p.tenant}/incoming/{doc_id}/v1{suffix}'
    with connection() as conn:
        conn.execute('''INSERT INTO documents(id,tenant_id,title,owner_sub,allowed_groups,s3_key,status,current_version)
                        VALUES (%s,%s,%s,%s,%s,%s,'pending',1)''',
                        (doc_id,p.tenant,body.filename,p.subject,AUDIENCES[body.audience],key))
        audit(conn,p.subject,p.tenant,'upload_requested',{'document_id':doc_id,'audience':body.audience})
    # Browser PUTs to S3; a separate completion request triggers synchronous ingestion.
    url=client('s3').generate_presigned_url('put_object',Params={'Bucket':settings().s3_bucket,
        'Key':key,'ContentType':'application/octet-stream'},ExpiresIn=300)
    return {'document_id':doc_id,'upload_url':url,'headers':{'Content-Type':'application/octet-stream'}}



class CompleteUpload(BaseModel):
    document_id:uuid.UUID

@app.post('/api/documents/complete')
def complete_upload(body:CompleteUpload,p:Principal=Depends(uploader)):
    with connection() as conn:
        row=conn.execute("""SELECT s3_key,status FROM documents WHERE id=%s AND tenant_id=%s""",
                         (body.document_id,p.tenant)).fetchone()
    if not row: raise HTTPException(404,'Document not found')
    if row['status']=='ready': return {'status':'ready'}
    if row['status']=='processing': raise HTTPException(409,'Already processing')
    if row['status']=='retired': raise HTTPException(409,'This document is being deleted')
    try:
        process_s3_key(row['s3_key'])
    except IngestError as exc:  # a problem with the file: tell the uploader what it is
        raise HTTPException(422,f'Upload failed: {exc}') from exc
    except Exception as exc:  # anything else stays in the server logs
        raise HTTPException(502,'Ingestion failed. Check server logs and document status.') from exc
    return {'status':'ready'}



@app.get('/api/documents')
def documents(page:int=Query(1,ge=1),size:int=Query(10,ge=1,le=100),q:str=Query('',max_length=100),p:Principal=Depends(principal)):
    """One page of the documents this role may read, newest first; q matches part of the name."""
    mine=(p.tenant,list(p.groups),p.subject,q.strip().lower())
    with connection() as conn:
        total=conn.execute('''SELECT count(*) AS total FROM documents
            WHERE tenant_id=%s AND (allowed_groups && %s::text[] OR owner_sub=%s) AND position(%s in lower(title))>0''',mine).fetchone()['total']
        page=min(page,max(1,-(-total//size)))  # the last page, if documents were deleted meanwhile
        rows=conn.execute('''SELECT id,title,status,current_version,created_at,allowed_groups,owner_sub FROM documents
            WHERE tenant_id=%s AND (allowed_groups && %s::text[] OR owner_sub=%s) AND position(%s in lower(title))>0
            ORDER BY created_at DESC,id LIMIT %s OFFSET %s''',(*mine,size,(page-1)*size)).fetchall()
    for row in rows: row['can_delete']=p.may_delete(row.pop('owner_sub'))
    return {'documents':rows,'total':total,'page':page}

@app.get('/documents/{document_id}',response_class=HTMLResponse)
def open_document(request:Request,document_id:uuid.UUID,download:bool=False):
    """Show or download a document, if this role may read it."""
    if not request.session.get('user'): return RedirectResponse('/login',303)
    p=principal(request)
    def page(status=200,**values): return templates.TemplateResponse(request,'document.html',values,status_code=status,headers={'Cache-Control':'no-store'})
    with connection() as conn:
        doc=conn.execute('''SELECT title,s3_key FROM documents
            WHERE tenant_id=%s AND (allowed_groups && %s::text[] OR owner_sub=%s) AND id=%s AND status IN ('ready','failed')''',
            (p.tenant,list(p.groups),p.subject,document_id)).fetchone()
    if not doc: return page(404,title='Document not found',message='It may have been deleted, or your role may not have access to it.')
    if download or doc['s3_key'].endswith('.pdf'): return RedirectResponse(viewer.link(doc,download),303)
    try: return page(title=doc['title'],parts=viewer.content(doc),can_download=True)
    except Exception:
        log.exception('Showing document %s failed',document_id)
        return page(502,title=doc['title'],message='This document could not be shown. Try downloading it.',can_download=True)

@app.delete('/api/documents/{document_id}')
def remove_document(document_id:uuid.UUID,p:Principal=Depends(require('teacher','admin'))):
    """Delete a document's search chunks, then its file, then its record, so a failure part-way can be retried."""
    with connection() as conn:
        # Wait for a recent upload to finish: its link still works for 5 minutes and could put the file back.
        # An older one was probably interrupted; if it is still running, ingestion removes its own chunks.
        doc=conn.execute("""SELECT title,owner_sub,s3_key,
            status IN ('pending','processing') AND created_at>now()-interval '15 minutes' AS busy
            FROM documents WHERE id=%s AND tenant_id=%s FOR UPDATE""",(document_id,p.tenant)).fetchone()
        if not doc: raise HTTPException(404,'Document not found')
        if not p.may_delete(doc['owner_sub']):
            raise HTTPException(403,'Only an admin, or the teacher who uploaded it and signed in with a password, can delete this.')
        if doc['busy']: raise HTTPException(409,'This document is still being uploaded or processed. Try again in a few minutes.')
        conn.execute("UPDATE documents SET status='retired' WHERE id=%s AND tenant_id=%s",(document_id,p.tenant))
    try:
        delete_document(p.tenant,str(document_id))
        client('s3').delete_object(Bucket=settings().s3_bucket,Key=doc['s3_key'])
    except Exception as exc:
        log.exception('Deleting document %s failed',document_id)
        raise HTTPException(502,'The document was not fully deleted. Delete it again to finish.') from exc
    with connection() as conn:
        if conn.execute('DELETE FROM documents WHERE id=%s AND tenant_id=%s RETURNING id',(document_id,p.tenant)).fetchone():
            audit(conn,p.subject,p.tenant,'document_deleted',{'document_id':str(document_id),'title':doc['title'],'owner':doc['owner_sub']})
    return {'deleted':True}




def screen(body:Ask,p:Principal):
    """Checks before any model call: 400 for a blocked question, a reply if it needs approval, else None."""
    reason=classify_input(body.question)
    if reason:
        with connection() as conn:
            audit(conn,p.subject,p.tenant,'guardrail_input_blocked',{'reason':reason})
        raise HTTPException(400,f'Input guardrail blocked this request ({reason}).')
    if settings().hitl_enabled and any(x in body.question.lower() for x in ('delete','export','send to','update policy')):
        with connection() as conn:
            row=conn.execute('INSERT INTO approvals(tenant_id,requester,question,status) VALUES (%s,%s,%s,%s) RETURNING id',(p.tenant,p.subject,body.question,'pending')).fetchone()
            audit(conn,p.subject,p.tenant,'approval_requested',{'id':str(row['id'])})
        return {'answer':'This request needs administrator approval before any action, so it has been sent for review.','sources':[],'status':'pending_approval','approval_id':str(row['id'])}

def take_turn(body:Ask,p:Principal,emit=None):
    """Answer one question and save it to the conversation. emit(text) gets the answer while it is written."""
    conversation_id=body.conversation_id or uuid.uuid4()
    prior=history(p.tenant,p.subject,conversation_id)
    with conversation(conversation_id,p.tenant,p.role):
        result=chat(p,body.question,prior,emit)
    if result.get('answer')=='The response was blocked by the sensitive-data output guardrail.':
        with connection() as conn:
            audit(conn,p.subject,p.tenant,'guardrail_output_blocked',{'conversation_id':str(conversation_id)})
        result['status']='guardrail_blocked'
        result['sources']=[]
    # Empty when it was stopped before any text was shown. Saving it now could land after the next question.
    if result['answer']: save_turn(p.tenant,p.subject,conversation_id,body.question,result['answer'],result['sources'])
    return {**result,'conversation_id':str(conversation_id)}

@app.post('/api/chat')
def ask(body:Ask,p:Principal=Depends(asker)):
    return screen(body,p) or take_turn(body,p)

@app.post('/api/chat/stream')
def ask_stream(body:Ask,p:Principal=Depends(asker)):
    """The same answer as /api/chat, as server-sent events: 'delta' pieces, then 'done' with the full reply, or 'error'."""
    held=screen(body,p)
    # no-transform keeps proxies such as Cloudflare from collecting the pieces to compress them.
    return StreamingResponse(events(lambda emit:held or take_turn(body,p,emit)),media_type='text/event-stream',
                             headers={'Cache-Control':'no-cache, no-transform'})

@app.get('/api/conversations/{conversation_id}/messages')
def conversation_messages(conversation_id:uuid.UUID,p:Principal=Depends(principal)):
    return {'conversation_id':str(conversation_id),'messages':list_messages(p.tenant,p.subject,p.groups,conversation_id)}

@app.post('/api/feedback')
def feedback(body:Feedback,p:Principal=Depends(principal)):
    with connection() as conn:
        conn.execute('INSERT INTO feedback(tenant_id,actor,rating,note) VALUES (%s,%s,%s,%s)',
                     (p.tenant,p.subject,body.rating,body.note))
    return {'saved':True}

@app.get('/api/admin/metrics')
def metrics(p:Principal=Depends(require('admin'))):
    with connection() as conn:
        docs=conn.execute('SELECT status,count(*) AS total FROM documents WHERE tenant_id=%s GROUP BY status',(p.tenant,)).fetchall()
        fb=conn.execute('SELECT rating,count(*) AS total FROM feedback WHERE tenant_id=%s GROUP BY rating',(p.tenant,)).fetchall()
    return {'documents':docs,'feedback':fb}




class ApprovalDecision(BaseModel):
    approve:bool
    
@app.get('/api/approvals')
def list_approvals(p:Principal=Depends(require('admin'))):
    with connection() as conn:
        rows=conn.execute("SELECT id,requester,question,status,reviewer,created_at,reviewed_at FROM approvals WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 100",(p.tenant,)).fetchall()
    return {'approvals':rows}

@app.post('/api/approvals/{approval_id}/decision')
def decide(approval_id:uuid.UUID,body:ApprovalDecision,p:Principal=Depends(require('admin'))):
    with connection() as conn:
        row=conn.execute("UPDATE approvals SET status=%s,reviewer=%s,reviewed_at=now() WHERE id=%s AND tenant_id=%s AND status='pending' RETURNING id",('approved' if body.approve else 'rejected',p.subject,approval_id,p.tenant)).fetchone()
        if not row: raise HTTPException(404,'Pending approval not found')
        audit(conn,p.subject,p.tenant,'approval_decided',{'id':str(approval_id),'approved':body.approve})
    # Approval is a decision record only; it never automatically executes a destructive action.
    return {'status':'approved' if body.approve else 'rejected','executed':False}

@app.get('/api/admin/guardrails')
def guardrail_metrics(p:Principal=Depends(require('admin'))):
    with connection() as conn:
        rows=conn.execute("""SELECT action,count(*) AS total FROM audit_events
            WHERE tenant_id=%s AND action IN ('guardrail_input_blocked','guardrail_output_blocked')
            GROUP BY action ORDER BY action""",(p.tenant,)).fetchall()
    return {'events':rows,'mode':'deterministic_demo','managed_bedrock_guardrails':False}
