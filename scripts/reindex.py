"""Embed every passage in the library again, in place, with the current worker.ingest.searchable() text.

Usage (from the project root): python scripts/reindex.py [--write]
Run it after changing how passages are embedded. Without --write it only counts them. The passages, their ids and
their access tags stay the same, so the chat keeps working while it runs. It does not suit a new embedding model:
that needs its own namespace, and the documents uploaded again.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.llm import embed  # noqa: E402
from app.vector import index, namespace  # noqa: E402
from worker.ingest import searchable  # noqa: E402


def main():
    ns = namespace(settings().tenant_id)
    ids = [i for page in index().list(prefix='', namespace=ns) for i in page]
    print(f'{len(ids)} passages in {ns}')
    if '--write' not in sys.argv: return print('Nothing changed. Add --write to embed them again.')
    def again(passage):
        meta = passage.metadata
        return {'id': passage.id, 'values': embed(searchable(meta['title'], meta['text'])), 'metadata': meta}
    for start in range(0, len(ids), 50):
        passages = index().fetch(ids=ids[start:start + 50], namespace=ns).vectors.values()
        with ThreadPoolExecutor(8) as pool: vectors = list(pool.map(again, passages))
        index().upsert(vectors=vectors, namespace=ns)
        print(f'{start + len(vectors)} done')


if __name__ == '__main__':
    main()
