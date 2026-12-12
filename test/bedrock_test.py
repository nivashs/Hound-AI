"""Manual smoke test: calls real Bedrock with the models configured in .env.

Run from the project root: python test/bedrock_test.py
Not collected by pytest (it costs a fraction of a cent and needs AWS credentials).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.aws import client, embed
from app.config import settings
from app.observability import flush

s = settings()
print('Region:', s.aws_region)

# Test 1: embeddings (Cohere Embed v3 by default)
print('Embedding model:', s.bedrock_embed_model)
print('Embedding dimension:', len(embed('Hello Amazon Bedrock', 'query')))

# Test 2: Nova Lite
reply = client('bedrock-runtime').converse(
    modelId=s.bedrock_chat_model,
    messages=[{'role': 'user', 'content': [{'text': 'Explain RAG in one sentence.'}]}],
    inferenceConfig={'maxTokens': 200},
)
print('Chat model:', s.bedrock_chat_model)
print('Response:', reply['output']['message']['content'][0]['text'])
flush()
