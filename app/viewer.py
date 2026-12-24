"""Opening an uploaded document in the browser. PDFs are shown by the browser itself, from a short-lived S3 link;
other types are shown on a page of the app, because browsers would only download them."""
import io
from pathlib import Path
from urllib.parse import quote
from docx import Document
from app.aws import client
from app.config import settings

TYPES = {'.pdf': 'application/pdf', '.txt': 'text/plain; charset=utf-8', '.md': 'text/markdown; charset=utf-8',
         '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}


def link(doc, download=False):
    """A link to the file that works for one minute. The type is set here, never taken from the uploaded file."""
    name = f"{'attachment' if download else 'inline'}; filename*=UTF-8''{quote(doc['title'], safe='')}"
    return client('s3').generate_presigned_url('get_object', ExpiresIn=60, Params={
        'Bucket': settings().s3_bucket, 'Key': doc['s3_key'],
        'ResponseContentType': TYPES[Path(doc['s3_key']).suffix], 'ResponseContentDisposition': name})


def content(doc):
    """The parts of a Word, Markdown or text file for document.html: (kind, value) pairs. All of it is plain text."""
    blob = client('s3').get_object(Bucket=settings().s3_bucket, Key=doc['s3_key'])['Body'].read()
    kind = Path(doc['s3_key']).suffix
    if kind != '.docx': return [('markdown' if kind == '.md' else 'plain', blob.decode('utf-8'))]
    parts = []
    for block in Document(io.BytesIO(blob)).iter_inner_content():
        if hasattr(block, 'rows'): parts.append(('table', [[cell.text for cell in row.cells] for row in block.rows]))
        elif block.text.strip():
            style = block.style.name
            parts.append(('heading' if style.startswith(('Heading', 'Title')) else 'item' if style.startswith('List') else 'text', block.text))
    return parts
