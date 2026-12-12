"""Manual smoke test: calls the real Gemini API with the key and models in .env.

Run from the project root: python test/gemini_test.py
Not collected by pytest (it needs GEMINI_API_KEY and makes real calls).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import gemini
from app.config import settings
from app.observability import flush

s = settings()
print('Embedding model:', s.gemini_embed_model)
print('Embedding dimension:', len(gemini.embed('Hello Gemini', 'query')))
print('Chat model:', s.gemini_chat_model)
print('Response:', gemini.answer('Answer in one sentence.', 'Explain RAG in one sentence.'))
flush()
