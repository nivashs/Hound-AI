"""LangSmith tracing for Hound-AI.

Nothing is sent unless LANGSMITH_TRACING=true and LANGSMITH_API_KEY is set.
The SDK reads its settings (LANGSMITH_ENDPOINT, LANGSMITH_PROJECT, ...) from
the environment, so .env is loaded here, before any traced module runs.

LangGraph nodes are traced automatically. Use trace() only for work LangGraph
cannot see (Bedrock calls, Pinecone calls, ingestion) so each call appears once.
"""
import logging
import os

from dotenv import load_dotenv
from langsmith import traceable, tracing_context
from langsmith.run_helpers import get_current_run_tree
from langsmith.run_trees import get_cached_client

load_dotenv()
log = logging.getLogger(__name__)


def enabled() -> bool:
    return os.getenv("LANGSMITH_TRACING", "false").strip().lower() in ("1", "true", "yes")


def initialize():
    """Log the tracing state once at startup. Never logs the API key."""
    if not enabled():
        log.info("LangSmith tracing disabled (LANGSMITH_TRACING is not true)")
    elif not os.getenv("LANGSMITH_API_KEY"):
        log.warning("LANGSMITH_TRACING is true but LANGSMITH_API_KEY is missing; traces will not be sent")
    else:
        log.info("LangSmith tracing enabled: project=%s endpoint=%s",
                 os.getenv("LANGSMITH_PROJECT", "default"),
                 os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com"))


def trace(name, run_type="chain", **kwargs):
    """Decorate a function as a LangSmith run (no-op while tracing is disabled)."""
    return traceable(name=name, run_type=run_type, **kwargs)


def conversation(thread_id, tenant, role=None):
    """Attach thread_id, tenant and role metadata to every run inside one chat turn (never names or emails)."""
    return tracing_context(metadata={"thread_id": str(thread_id), "tenant": tenant, "role": role})


def record_llm(model, usage=None):
    """Add model name and token usage to the current LLM run, if one is active."""
    run = get_current_run_tree()
    if run is None:
        return
    run.add_metadata({"ls_provider": "amazon_bedrock", "ls_model_name": model})
    if usage:
        run.set(usage_metadata={
            "input_tokens": usage.get("inputTokens", 0),
            "output_tokens": usage.get("outputTokens", 0),
            "total_tokens": usage.get("totalTokens", 0),
        })


def flush():
    """Send queued traces now; call before the process exits."""
    if enabled():
        try:
            from langchain_core.tracers.langchain import wait_for_all_tracers
            wait_for_all_tracers()  # LangGraph / LangChain runs
            get_cached_client().flush()  # @traceable runs
        except Exception:
            log.exception("LangSmith flush failed")
