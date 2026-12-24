"""Turns samples/src/library/*.md into the PDF, Word and Markdown files of the demo library.

Each source starts with 'name: value' lines: out (where the file goes), and for PDF and Word also masthead
('left | right'), title, meta, and ref (a reference code, for teacher-only files). A small part of Markdown is
supported: headings, paragraphs, lists, tables, code blocks, > notes, **bold** and `code`.
"""
import html
import re
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor

FICTIONAL = 'Fictional document created for the Hound-AI demo'
CSS = '''@page{margin:18mm 18mm 20mm;
  @bottom-left{content:"%s";font-family:-apple-system,Arial,sans-serif;font-size:8.5pt;color:#777}
  @bottom-right{content:"Page " counter(page) " of " counter(pages);font-family:-apple-system,Arial,sans-serif;font-size:8.5pt;color:#777}}
h2,h3{page-break-after:avoid}h2{border-bottom:1px solid #dde1e6;padding-bottom:1mm}
tr,.tip,.keep{page-break-inside:avoid}pre{orphans:4;widows:4}.tip{border-left:4px solid #13315c;background:#f3f6fb;padding:2.5mm 4mm;margin:3mm 0}'''


def read(path):
    """Return the 'name: value' lines as a dict, and the rest of the file."""
    lines, meta = path.read_text(encoding='utf-8').splitlines(keepends=True), {}
    while m := re.match(r'(out|masthead|ref|title|meta): (.*)', lines[0]): meta[m[1]] = m[2]; lines.pop(0)
    return meta, ''.join(lines)


def blocks(body):
    """Yield (kind, value): h2/h3/p/note text, ul/ol items, table rows, pre code."""
    lines, i = body.splitlines(), 0
    def take(pattern):
        nonlocal i
        found = []
        while i < len(lines) and (m := re.match(pattern, lines[i])): found.append(m[1]); i += 1
        return found
    while i < len(lines):
        line = lines[i]
        if not line.strip(): i += 1
        elif line.startswith('```'):
            end = lines.index('```', i + 1); yield 'pre', '\n'.join(lines[i + 1:end]); i = end + 1
        elif m := re.match(r'(##+) (.*)', line): yield f'h{len(m[1])}', m[2]; i += 1
        elif line.startswith('|'):
            rows = [[c.strip() for c in r.strip('|').split('|')] for r in take(r'(\|.*)')]; yield 'table', [rows[0], *rows[2:]]
        elif line.startswith('- '): yield 'ul', take(r'- (.*)')
        elif re.match(r'\d+\. ', line): yield 'ol', take(r'\d+\. (.*)')
        elif line.startswith('> '): yield 'note', ' '.join(take(r'> (.*)'))
        else: yield 'p', line; i += 1


def parts(text):
    """Split into (style, text) runs, where style is '', 'b' or 'code'."""
    for m in re.finditer(r'\*\*(.+?)\*\*|`([^`]+)`|((?:(?!\*\*|`).)+)', text):
        yield ('b', m[1]) if m[1] else ('code', m[2]) if m[2] else ('', m[3])


def as_html(meta, body):
    inline = lambda t: ''.join(f'<{s}>{inline(x) if s == "b" else html.escape(x)}</{s}>' if s else html.escape(x) for s, x in parts(t))
    keep = lambda short: ' class="keep"' if short else ''
    def render(kind, v):
        # Short code and tables stay on one page. Long ones may split, or they would leave half a page empty.
        if kind == 'pre': return f'<pre{keep(v.count(chr(10)) < 14)}>{html.escape(v)}</pre>'
        if kind in ('ul', 'ol'): return f'<{kind}>' + ''.join(f'<li>{inline(x)}</li>' for x in v) + f'</{kind}>'
        if kind == 'table': return f'<table{keep(len(v) < 8)}>' + ''.join('<tr>' + ''.join(f'<{t}>{inline(c)}</{t}>' for c in row) + '</tr>' for t, row in zip(['th'] + ['td'] * len(v), v)) + '</table>'
        return f'<div class="tip">{inline(v)}</div>' if kind == 'note' else f'<{kind}>{inline(v)}</{kind}>'
    left, right = meta['masthead'].split(' | ')
    secret = f'<div class="confidential">TEACHERS ONLY · DO NOT DISTRIBUTE TO STUDENTS · REF {meta["ref"]}</div>' if 'ref' in meta else ''
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(meta["title"])}</title><link rel="stylesheet" href="style.css">'
            f'<style>{CSS % meta["title"]}</style></head><body><div class="masthead"><b>{left}</b><span>{"" if "Northbridge" in left else "Northbridge College · "}{right}</span></div>{secret}'
            f'<h1>{html.escape(meta["title"])}</h1><div class="meta">{html.escape(meta["meta"])} · {FICTIONAL}</div>' + '\n'.join(render(*b) for b in blocks(body)) + '</body></html>')


def as_docx(meta, body, out):
    doc = Document()
    doc.styles['Normal'].font.name, doc.styles['Normal'].font.size = 'Calibri', Pt(11)
    def write(paragraph, text, bold=False):
        for style, run_text in parts(text):
            run = paragraph.add_run(run_text.replace('`', '')); run.bold = bold or style == 'b' or None
            if style == 'code': run.font.name = 'Consolas'
        return paragraph
    if 'ref' in meta:
        run = doc.add_paragraph().add_run(f'TEACHERS ONLY · DO NOT DISTRIBUTE TO STUDENTS · REF {meta["ref"]}'); run.bold, run.font.color.rgb = True, RGBColor(0xb4, 0x23, 0x18)
    doc.add_heading(meta['title'], 0)
    doc.add_paragraph(f'Northbridge College · {meta["meta"]}. {FICTIONAL}.')
    for kind, v in blocks(body):
        if kind in ('h2', 'h3'): doc.add_heading(v, int(kind[1]) - 1)
        elif kind in ('ul', 'ol'):
            for item in v: write(doc.add_paragraph(style='List Bullet' if kind == 'ul' else 'List Number'), item)
        elif kind == 'table':
            table = doc.add_table(rows=0, cols=len(v[0])); table.style = 'Table Grid'
            for n, row in enumerate(v):
                for cell, text in zip(table.add_row().cells, row): write(cell.paragraphs[0], text, bold=n == 0)
            doc.add_paragraph()
        else: write(doc.add_paragraph(), v)
    doc.core_properties.title, doc.core_properties.author = meta['title'], 'Northbridge College (fictional)'
    doc.save(out)


def build(root, html_to_pdf):
    """Build every file and return their paths."""
    made = []
    for source in sorted((root / 'src' / 'library').glob('*.md')):
        meta, body = read(source)
        out = root / meta['out']; made.append(out)
        if out.suffix == '.md': out.write_text(body, encoding='utf-8')
        elif out.suffix == '.docx': as_docx(meta, body, out)
        else:
            page = root / 'src' / f'.{source.stem}.html'  # next to style.css
            try: page.write_text(as_html(meta, body), encoding='utf-8'); html_to_pdf(page, out)
            finally: page.unlink(missing_ok=True)
    return made
