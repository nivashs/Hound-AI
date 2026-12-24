import io
import logging
import re
from pathlib import Path
from docx import Document
from pypdf import PdfReader
from app.aws import client
from app.llm import embed
from app.vector import upsert, delete_chunks, namespace
from app.config import settings
from app.db import connection, audit
from app.observability import trace, initialize

initialize()

logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger('hound.worker')


class IngestError(ValueError):
    """A problem with the uploaded file itself; its message is safe to show the uploader."""


def docx_text(doc):
    # Paragraphs and tables in document order; each table row becomes one 'cell | cell' line.
    lines=[]
    for block in doc.iter_inner_content():
        if hasattr(block,'rows'):
            for row in block.rows:
                cells=[]
                for c in row.cells:  # merged cells repeat, so skip a cell equal to the one before
                    if not cells or c.text.strip()!=cells[-1]: cells.append(c.text.strip())
                lines.append(' | '.join(cells))
        else: lines.append(block.text)
    return '\n'.join(lines)


def parse(blob:bytes, suffix:str):
    if suffix=='.pdf':
        reader=PdfReader(io.BytesIO(blob))
        return [(i+1,page.extract_text() or '') for i,page in enumerate(reader.pages)]
    if suffix=='.docx':
        doc=Document(io.BytesIO(blob))
        return [(1,docx_text(doc))]
    return [(1,blob.decode('utf-8'))]



def chunks(text, size=1200, overlap=180):
    text=' '.join(text.split())
    pos=0
    while pos<len(text):
        yield text[pos:pos+size]
        if pos+size>=len(text): break
        pos+=size-overlap




def searchable(title, part):
    """The text that is embedded: the document's name, then the passage. Without the name, a passage from the middle
    of a CS101 document looks the same as one from CS102."""
    return re.sub(r'[_-]+',' ',Path(title).stem)+'\n'+part


@trace("ingest_document")
def process_s3_key(key):
    s=settings()
    with connection() as conn:
        doc=conn.execute('SELECT * FROM documents WHERE s3_key=%s FOR UPDATE',(key,)).fetchone()
        if not doc or doc['status']=='ready': return
        if doc['status'] not in ('pending','failed'): return
        conn.execute("UPDATE documents SET status='processing' WHERE id=%s",(doc['id'],))
    vectors=[]
    try:
        obj=client('s3').get_object(Bucket=s.s3_bucket,Key=key)
        if obj['ContentLength']>s.max_upload_bytes: raise IngestError('The file is larger than the 10 MB limit.')
        blob=obj['Body'].read(s.max_upload_bytes+1)
        if len(blob)>s.max_upload_bytes: raise IngestError('The file is larger than the 10 MB limit.')
        if Path(key).suffix.lower()=='.pdf' and not blob.startswith(b'%PDF'): raise IngestError('This file is not a valid PDF.')
        try: pages=parse(blob,Path(key).suffix.lower())
        except Exception as exc: raise IngestError('The file could not be read; it may be damaged or in an unsupported format.') from exc
        parts=[(page,part) for page,text in pages for part in chunks(text)]
        if not parts: raise IngestError('No text could be extracted. Scanned or image-only PDFs need OCR first; upload a PDF with selectable text.')
        for i,(page,part) in enumerate(parts):
            vectors.append({'id':f'{doc["id"]}:{doc["current_version"]}:{i}',
                'values':embed(searchable(doc['title'],part)),'metadata':{'document_id':str(doc['id']),
                'title':doc['title'],'page':page,'text':part,
                'owner_sub':doc['owner_sub'],'allowed_groups':doc['allowed_groups']}})
        # Keep batches small; Pinecone metadata must fit the index's limits.
        for i in range(0,len(vectors),50): upsert(doc['tenant_id'],vectors[i:i+50])
        with connection() as conn:
            if not conn.execute("UPDATE documents SET status='ready' WHERE id=%s AND status='processing' RETURNING id",(doc['id'],)).fetchone():
                raise IngestError('This document was deleted while it was being processed.')
            audit(conn,doc['owner_sub'],doc['tenant_id'],'ingest_ready',{'document_id':str(doc['id']),'chunks':len(parts)})
        log.info('Ingested document %s chunks=%d',doc['id'],len(parts))
    except Exception as exc:
        log.exception('Ingestion failed for key %s',key)
        reason=str(exc) if isinstance(exc,IngestError) else 'internal error'
        with connection() as conn:
            kept=conn.execute("UPDATE documents SET status='failed' WHERE id=%s AND status='processing' RETURNING id",(doc['id'],)).fetchone()
            audit(conn,doc['owner_sub'],doc['tenant_id'],'ingest_failed',{'document_id':str(doc['id']),'reason':reason})
        if not kept:  # deleted meanwhile, so nothing else would ever remove these chunks from search
            for i in range(0,len(vectors),50): delete_chunks([v['id'] for v in vectors[i:i+50]],namespace(doc['tenant_id']))
        raise
