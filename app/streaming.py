"""Server-sent events for answers that are shown while they are being written."""
import asyncio
import json
import logging
import threading

log = logging.getLogger(__name__)


async def events(work):
    """Run work(emit) in a thread and yield its events: any number of 'delta', then one 'done' or 'error'.

    work calls emit(text) for each piece and returns the final result as a dict. emit returns False once
    the browser has gone (Stop, New chat or a closed tab), so the model call can end early;
    emit('') sends nothing and only asks that question.
    The whole turn runs in one thread so that the LangSmith conversation context covers all of it.
    """
    loop, queue, gone = asyncio.get_running_loop(), asyncio.Queue(), threading.Event()

    def put(event): loop.call_soon_threadsafe(queue.put_nowait, event)

    def emit(text):
        if text and not gone.is_set(): put({'type': 'delta', 'text': text})
        return not gone.is_set()

    def run():
        try:
            put({'type': 'done', **work(emit)})
        except Exception:
            log.exception('Streaming an answer failed')
            put({'type': 'error', 'detail': 'Something went wrong while writing the answer.'})

    threading.Thread(target=run, daemon=True).start()
    try:
        while True:
            event = await queue.get()
            yield f'data: {json.dumps(event)}\n\n'
            if event['type'] != 'delta': return
    finally:
        gone.set()
