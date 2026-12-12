import json
from functools import lru_cache
import boto3
from botocore.config import Config
from app.config import settings
from app.observability import trace, record_llm

@lru_cache
def client(service):
    s = settings()
    # Explicit .env credentials for local tutorials; otherwise use AWS's default credential chain
    # (recommended for ECS task roles and other deployed environments).
    if bool(s.aws_access_key_id) != bool(s.aws_secret_access_key):
        raise ValueError('Set both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or neither.')
    options = {'region_name': s.aws_region}
    if service == 's3':
        # Presigned upload URLs must use the bucket's regional endpoint with SigV4; the legacy
        # global endpoint redirects (307) for buckets outside us-east-1 and browsers fail on it.
        options['config'] = Config(signature_version='s3v4', s3={'addressing_style': 'virtual'})
    if s.aws_access_key_id and s.aws_secret_access_key:
        options.update(aws_access_key_id=s.aws_access_key_id,
                       aws_secret_access_key=s.aws_secret_access_key)
       
    return boto3.client(service, **options)


@trace("bedrock_embed",run_type="embedding",process_outputs=lambda vector:{"dimensions":len(vector)})
def embed(text, kind='document'):
    # kind: 'document' for chunks being indexed, 'query' for a user's question.
    # Cohere Embed v3 (default; runs in Singapore) is tuned differently for each; Titan v2 ignores it.
    model = settings().bedrock_embed_model
    cohere = model.startswith('cohere.')
    if cohere:
        body = {'texts': [text[:2048]], 'truncate': 'END',
                'input_type': 'search_query' if kind == 'query' else 'search_document'}
    else:
        body = {'inputText': text, 'dimensions': settings().embed_dim, 'normalize': True}
    result = client('bedrock-runtime').invoke_model(modelId=model, body=json.dumps(body))
    data = json.loads(result['body'].read())
    return data['embeddings'][0] if cohere else data['embedding']


@trace("bedrock_answer",run_type="llm")
def answer(system, prompt):
    model = settings().bedrock_chat_model
    resp = client('bedrock-runtime').converse(modelId=model,
       system=[{'text': system}], messages=[{'role':'user','content':[{'text':prompt}]}],
       inferenceConfig={'maxTokens':750,'temperature':0.1})
    usage = resp.get('usage') or {}
    record_llm(model, usage.get('inputTokens', 0), usage.get('outputTokens', 0), 'amazon_bedrock')
    return ''.join(x.get('text','') for x in resp['output']['message']['content'])
