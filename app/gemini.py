from functools import lru_cache
from threading import Lock
from google import genai
from google.genai import types
from app.config import settings
from app.observability import trace, record_llm


creating = Lock()


def client():
    # One at a time: lru_cache lets simultaneous first calls each create a client, and the SDK closes the
    # ones that are not kept while their requests are still running.
    with creating: return create_client()


@lru_cache
def create_client():
    key = settings().gemini_api_key
    if not key:
        raise RuntimeError('GEMINI_API_KEY is not set, but CHAT_PROVIDER or EMBED_PROVIDER is gemini.')
    return genai.Client(api_key=key)


@trace("gemini_embed",run_type="embedding",process_outputs=lambda vector:{"dimensions":len(vector)})
def embed(text, kind='document'):
    # Same idea as Cohere's input_type: chunks and questions are embedded for their role in retrieval.
    result = client().models.embed_content(model=settings().gemini_embed_model, contents=text,
        config=types.EmbedContentConfig(task_type='RETRIEVAL_QUERY' if kind == 'query' else 'RETRIEVAL_DOCUMENT',
                                         output_dimensionality=settings().embed_dim))
    return list(result.embeddings[0].values)


def request(system, prompt):
    model = settings().gemini_chat_model
    # Gemini 3 models think before answering; 'low' skips most of it, roughly halving response time.
    level = settings().gemini_thinking_level
    thinking = types.ThinkingConfig(thinking_level=level) if level and not model.startswith('gemini-2') else None
    return dict(model=model, contents=prompt,
        config=types.GenerateContentConfig(system_instruction=system, temperature=0.1, thinking_config=thinking,
                                           max_output_tokens=settings().gemini_max_output_tokens))


def record_usage(usage):
    record_llm(settings().gemini_chat_model, getattr(usage, 'prompt_token_count', 0) or 0,
               getattr(usage, 'candidates_token_count', 0) or 0, 'google')


@trace("gemini_answer",run_type="llm")
def answer(system, prompt):
    resp = client().models.generate_content(**request(system, prompt))
    record_usage(resp.usage_metadata)
    return resp.text or ''


@trace("gemini_answer",run_type="llm",reduce_fn=''.join)
def stream(system, prompt):
    for chunk in client().models.generate_content_stream(**request(system, prompt)):
        # Totals so far, recorded with every piece so that an answer stopped early still has its token usage.
        if chunk.usage_metadata: record_usage(chunk.usage_metadata)
        if chunk.text: yield chunk.text
