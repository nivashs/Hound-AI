"""Build docs/hound-ai-overview.pdf from docs/src/overview.html.

Usage (from the project root, with the venv active):  python docs/build_overview.py

The diagrams come from README.md: each "diagram: NAME" comment in the page is replaced by the Mermaid
block under the same comment in the README. Add LR after the name to lay it out from left to right. Needs Chrome (set CHROME=/path/to/chrome if it is not found)
and an internet connection, because the page loads Mermaid from a CDN.
"""
import html
import re
import sys
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from samples.build_samples import run_chrome  # noqa: E402

SRC, OUT = ROOT / 'docs/src/overview.html', ROOT / 'docs/hound-ai-overview.pdf'
MARK = r'<!-- diagram: (\w+)( LR)? -->'


def main():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    diagrams = {name: code for name, _, code in re.findall(MARK + r'\n```mermaid\n(.*?)```', readme, re.S)}
    def draw(m):
        code = diagrams[m[1]].replace('flowchart TD', 'flowchart LR') if m[2] else diagrams[m[1]]
        return f'<pre class="mermaid {m[1]}">{html.escape(code)}</pre>'
    page = re.sub(MARK, draw, SRC.read_text(encoding='utf-8'))
    built = SRC.with_name('.overview.build.html')  # next to the source, so that relative image paths work
    try:
        built.write_text(page, encoding='utf-8')
        run_chrome('--no-pdf-header-footer', '--virtual-time-budget=20000', f'--print-to-pdf={OUT}', built.as_uri())
    finally:
        built.unlink(missing_ok=True)
    pages = [p.extract_text() for p in PdfReader(OUT).pages]
    if 'flowchart' in ''.join(pages): sys.exit('A diagram was not drawn. Check the internet connection and the Mermaid code.')
    print(f'{OUT.relative_to(ROOT)}: {len(pages)} pages, {len(diagrams)} diagrams')


if __name__ == '__main__':
    main()
