from app.observability import trace
import logging
import time
from functools import lru_cache
from pinecone import Pinecone, ServerlessSpec
from app.config import settings
from app.llm import PROVIDERS


log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def index():
    """Return an initialized Pinecone index. Safe for repeated requests in one process."""
    s = settings()
    if not s.pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is missing from .env")
    if not s.pinecone_index_name:
        raise RuntimeError("PINECONE_INDEX_NAME is missing from .env")
    pc = Pinecone(api_key=s.pinecone_api_key)
    name = s.pinecone_index_name
    # Describe rather than list: avoids listing every index and works for existing indexes.
    try:
        info = pc.describe_index(name)
    except Exception as exc:
        # Only create on an actual 404; never hide auth/network failures.
        if getattr(exc, 'status', None) != 404:
            raise
        log.info('Creating Pinecone index %s (dimension=%d, metric=cosine)', name, s.embed_dim)
        try:
            pc.create_index(name=name, dimension=s.embed_dim, metric='cosine',
                spec=ServerlessSpec(cloud=s.pinecone_cloud, region=s.pinecone_region))
        except Exception as create_exc:
            # Another process may have created the index concurrently.
            if getattr(create_exc, 'status', None) != 409:
                raise
        info = pc.describe_index(name)
    if int(info.dimension) != s.embed_dim:
        raise ValueError(f'Pinecone index {name} dimension={info.dimension}, expected {s.embed_dim}. '
                         'Use a different index name or matching EMBED_DIM.')
    if str(info.metric).lower() != 'cosine':
        raise ValueError(f'Pinecone index {name} must use cosine metric, got {info.metric}')
    deadline = time.monotonic() + s.pinecone_ready_timeout
    while not pc.describe_index(name).status['ready']:
        if time.monotonic() >= deadline:
            raise TimeoutError(f'Pinecone index {name} was not ready within {s.pinecone_ready_timeout}s')
        time.sleep(3)
    log.info('Pinecone index %s ready', name)
    return pc.Index(name)

def namespace(tenant, provider=None):
    # Vectors from different embedding models can't be compared, so each embedding provider
    # keeps its own namespace (Bedrock keeps the original name).
    provider = provider or settings().embed_provider
    return f'tenant-{tenant}' if provider == 'bedrock' else f'tenant-{tenant}-{provider}'

@trace("pinecone_upsert",run_type="tool",process_inputs=lambda i:{"tenant":i["tenant"],"records":len(i["records"])})
def upsert(tenant, records):
    return index().upsert(vectors=records, namespace=namespace(tenant))

@trace("pinecone_search",run_type="retriever",process_inputs=lambda i:{"tenant":i["tenant"],"limit":settings().search_limit})
def search(tenant, vector, groups, owner):
    acl = {'$or': [{'allowed_groups': {'$in': list(groups)}},
                   {'owner_sub': {'$eq': owner}}]}
    result = index().query(vector=vector, top_k=settings().search_limit, include_metadata=True,
                           namespace=namespace(tenant), filter=acl)
    return [{'id': m.id, 'score': m.score, 'metadata': m.metadata or {}}
            for m in result.matches]

@trace("pinecone_delete",run_type="tool")
def delete_document(tenant, document_id):
    # Chunk ids start with the document id (worker/ingest.py). Every provider's namespace is cleared,
    # because the document may have been indexed before EMBED_PROVIDER was switched.
    for provider in PROVIDERS:
        ns = namespace(tenant, provider)
        for ids in list(index().list(prefix=f'{document_id}:', namespace=ns)):
            delete_chunks(ids, ns)

def delete_chunks(ids, ns):
    index().delete(ids=ids, namespace=ns)
