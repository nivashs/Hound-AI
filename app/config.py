from functools import lru_cache
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_file='.env',extra='ignore')
    aws_region:str='ap-southeast-1'  # Singapore
    aws_access_key_id:str=''
    aws_secret_access_key:str=''
    s3_bucket:str=''
    database_url:str=''  # Neon PostgreSQL connection string (with sslmode=require)
    bedrock_embed_model:str='cohere.embed-multilingual-v3'  # 1024 dimensions; runs in Singapore
    bedrock_chat_model:str='apac.amazon.nova-lite-v1:0'  # APAC inference profile, called from Singapore
    embed_dim:int=1024
    # Who answers and who embeds; independent. Changing embed_provider means re-uploading documents.
    chat_provider:Literal['bedrock','gemini']='bedrock'
    embed_provider:Literal['bedrock','gemini']='bedrock'
    gemini_api_key:str=''
    gemini_chat_model:str='gemini-3.5-flash-lite'
    gemini_thinking_level:str='low'  # Gemini 3 models: low, medium or high; empty = model default
    gemini_embed_model:str='gemini-embedding-2'  # output size set to embed_dim (1024)
    gemini_max_output_tokens:int=2048  # includes any 'thinking' tokens the model uses
    max_upload_bytes:int=10485760
    pinecone_api_key:str=''
    pinecone_index_name:str='hound-ai-index'
    pinecone_cloud:str='aws'
    pinecone_region:str='us-east-1'
    pinecone_ready_timeout:int=180
    min_relevance:float=0.25
    search_limit:int=8  # passages given to the model for each question
    hitl_enabled:bool=True
    memory_turns:int=6
    tenant_id:str='college'  # the college; Pinecone namespace tenant-<id>
    session_secret:str=''  # signs the login cookie; required
    session_hours:int=8
    cookie_secure:bool=False  # set true when served over https
    demo_password:str=''  # used only by scripts/init_db.py to seed demo accounts
    demo_login:bool=False  # one-click sign-in as any demo account (no password); for demos only
    demo_login_roles:str=''  # comma-separated roles allowed one-click sign-in when demo_login is off, e.g. student,teacher
    demo_questions_per_hour:int=0  # for each visitor who signed in with one click; 0 = no limit (app/limits.py)
    demo_questions_per_day:int=0  # for all of those visitors together; 0 = no limit
    visitor_ip_header:str=''  # the header that holds the visitor's address, only when a trusted proxy always sets it


@lru_cache
def settings() -> Settings:
    return Settings()