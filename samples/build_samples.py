"""Build the Hound-AI sample documents (fictional Northbridge College, CS102).

Usage (from the project root, with the venv active):  python samples/build_samples.py

Renders samples/src/*.html to PDF with headless Chrome or Chromium, writes the
marking rubric as DOCX with python-docx, makes an image-only "scanned" PDF, builds
the files described in samples/src/library (see samples/library.py), then
checks every PDF with pypdf (the library the ingester uses) and prints a summary.
Set CHROME=/path/to/chrome if it is not found automatically.
"""
import base64
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.shared import Pt
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from samples import library  # noqa: E402

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'
EVERYONE, TEACHERS, EDGE = ROOT / 'everyone', ROOT / 'teachers-only', ROOT / 'edge-cases'

PDFS = {
    'student_handbook.html': EVERYONE / 'student_handbook.pdf',
    'cs102_lecture05_linked_lists.html': EVERYONE / 'cs102_lecture05_linked_lists.pdf',
    'cs102_lab_worksheet3.html': EVERYONE / 'cs102_lab_worksheet3.pdf',
    'cs102_answer_key_lab3_midterm.html': TEACHERS / 'cs102_answer_key_lab3_midterm.pdf',
    'staff_meeting_notes.html': TEACHERS / 'staff_meeting_notes.pdf',
    'cs102_midterm_study_tips.html': EDGE / 'cs102_midterm_study_tips.pdf',
}
SCANNED_SRC, SCANNED_OUT = 'lab_closure_notice.html', EDGE / 'lab_closure_notice_scanned.pdf'
RUBRIC_OUT = TEACHERS / 'cs102_assignment2_marking_rubric.docx'


def chrome():
    candidates = [os.getenv('CHROME'), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                  '/Applications/Chromium.app/Contents/MacOS/Chromium',
                  shutil.which('google-chrome'), shutil.which('chromium'), shutil.which('chromium-browser')]
    for c in candidates:
        if c and Path(c).exists(): return c
    sys.exit('Chrome/Chromium not found; set CHROME=/path/to/chrome')


def run_chrome(*args):
    subprocess.run([chrome(), '--headless=new', '--disable-gpu', '--hide-scrollbars', *args],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def html_to_pdf(src: Path, out: Path):
    run_chrome('--no-pdf-header-footer', f'--print-to-pdf={out}', src.as_uri())


def scanned_pdf(src: Path, out: Path):
    """Screenshot the page, then print a page holding only that image: a PDF with no text layer."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / 'scan.png'
        run_chrome('--window-size=1240,1754', f'--screenshot={png}', src.as_uri())
        data = base64.b64encode(png.read_bytes()).decode()
        page = Path(tmp) / 'scan.html'
        page.write_text('<style>@page{size:A4;margin:0}body{margin:0}img{width:210mm;height:297mm;display:block}</style>'
                        f'<img src="data:image/png;base64,{data}">')
        html_to_pdf(page, out)


def rubric_docx(out: Path):
    doc = Document()
    doc.styles['Normal'].font.size = Pt(11)
    doc.add_heading('CS102 Assignment 2 — Marking Rubric', 0)
    doc.add_paragraph('Northbridge College · School of Computing · TEACHERS ONLY · Rubric code MAPLE-5. '
                      'Fictional sample document for testing Hound-AI.')
    doc.add_paragraph('Assignment 2: implement a LinkedList class with push_front, append, remove_first, '
                      'reverse and __len__. Total 50 marks. Marker moderation: second-mark any script within '
                      '2 marks of a grade boundary.')
    table = doc.add_table(rows=1, cols=3)
    table.style = 'Table Grid'
    for cell, text in zip(table.rows[0].cells, ('Criterion', 'Marks', 'Full marks when')):
        cell.text = text
    rows = [
        ('Correctness of all five methods', '20', 'Hidden test suite passes all 25 tests (rubric MAPLE-5); 0.8 marks per test'),
        ('Edge cases', '10', 'Empty list, single node, value in head and value missing are all handled'),
        ('Time complexity', '8', 'push_front and __len__ are O(1); __len__ uses a stored size, not traversal'),
        ('Code quality', '7', 'Clear names, docstrings, no duplicated traversal logic'),
        ('Tests written by the student', '5', 'At least 8 meaningful unit tests, including edge cases'),
    ]
    for row in rows:
        for cell, text in zip(table.add_row().cells, row):
            cell.text = text
    doc.add_heading('Common deductions', level=2)
    for item in ('−5: __len__ traverses the list instead of using a stored size',
                 '−3: reverse() builds a new list instead of reversing in place',
                 '−2: missing "Tools used" section (Student Handbook, section 8)'):
        doc.add_paragraph(item, style='List Bullet')
    doc.save(out)


def main():
    for d in (EVERYONE, TEACHERS, EDGE): d.mkdir(exist_ok=True)
    for src, out in PDFS.items(): html_to_pdf(SRC / src, out)
    scanned_pdf(SRC / SCANNED_SRC, SCANNED_OUT)
    rubric_docx(RUBRIC_OUT)
    library.build(ROOT, html_to_pdf)
    print(f'{"file":62} {"pages":>5} {"text chars":>10}')
    for pdf in sorted(ROOT.glob('*/*.pdf')):
        reader = PdfReader(pdf)
        chars = sum(len(p.extract_text() or '') for p in reader.pages)
        print(f'{str(pdf.relative_to(ROOT)):62} {len(reader.pages):>5} {chars:>10}')
    print(f'{str(RUBRIC_OUT.relative_to(ROOT)):62} {"docx":>5}')


if __name__ == '__main__':
    main()
