from app.observability import trace
import re
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import TypedDict,Any
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph,START,END
from app.llm import embed,answer,stream
from app.vector import search
from app.config import settings
from app.guardrails import check_input,check_output,release


class State(TypedDict,total=False):
    question:str
    principal:Any
    passages:list
    answer:str
    sources:list
    status:str
    history:list


def guard(s): return {'question':check_input(s['question'])}


# Where a second question starts: after a question mark, or at 'and' followed by a question word.
NEXT_QUESTION=re.compile(r'\?\s+(?:and\s+)?|,?\s+and\s+(?=(?:what|when|where|which|who|why|how|can|could|do|does|did|is|are|will|would|should|may)\b)',re.I)


def searches(question,query):
    """The texts to search for: the whole query, and each part of a question that asks several things. One search for
    two unrelated things finds passages that are a little like both, and can miss the best one for either."""
    parts=[x.strip(' ?.') for x in NEXT_QUESTION.split(question)]
    parts=[x for x in parts if len(x.split())>=3][:3]
    return [query,*parts] if len(parts)>1 else [query]


def merge(results,limit):
    """Take the best of each search in turn, without repeats, until there are enough passages."""
    found={}
    for rank in range(max(map(len,results),default=0)):
        for hits in results:
            if rank<len(hits): found.setdefault(hits[rank]['id'],hits[rank])
    return list(found.values())[:limit]


def retrieve(s):
    p=s['principal']
    # Include the most recent user question for short follow-ups such as 'summarize that'.
    prior_questions=[m['content'] for m in s.get('history',[]) if m['role']=='user']
    query=(prior_questions[-1]+'\nFollow-up: '+s['question']) if prior_questions else s['question']
    def find(text): return [h for h in search(p.tenant,embed(text,'query'),p.groups,p.subject) if h['score']>=settings().min_relevance]
    texts=searches(s['question'],query)
    # At the same time, each in a copy of this context so that LangSmith keeps them in one trace.
    with ThreadPoolExecutor(len(texts)) as pool: results=[f.result() for f in [pool.submit(copy_context().run,find,t) for t in texts]]
    hits=merge(results,settings().search_limit)
    sources=[{'index':i+1,'document_id':h['metadata'].get('document_id',''),'title':h['metadata'].get('title',''), 'page':h['metadata'].get('page',1),'excerpt':h['metadata'].get('text','')[:320]} for i,h in enumerate(hits)]
    return {'passages':hits,'sources':sources}



def route(s): return 'generate' if s['passages'] else 'no_evidence'


def no_evidence(s): return {'answer':'I could not find supporting evidence in documents you are authorized to access.','status':'no_evidence'}



def generate(s,config:RunnableConfig):
    evidence='\n\n'.join(f'[{i+1}] {h["metadata"].get("title", "Document")}, page {h["metadata"].get("page",1)}: {h["metadata"].get("text", "")}' for i,h in enumerate(s['passages']))
    args=(s['question'],evidence,s.get('history',[]),s['principal'].role)
    emit=config.get('configurable',{}).get('emit')
    return {'answer':release(stream(*args),emit) if emit else answer(*args),'status':'answered'}



def validate(s): return {'answer':check_output(s['answer'])}



def make_graph():
    g=StateGraph(State)
    for name,fn in [('guard',guard),('retrieve',retrieve),('no_evidence',no_evidence),('generate',generate),('validate',validate)]:g.add_node(name,fn)
    g.add_edge(START,'guard');g.add_edge('guard','retrieve')
    g.add_conditional_edges('retrieve',route,{'generate':'generate','no_evidence':'no_evidence'})
    g.add_edge('generate','validate');g.add_edge('validate',END);g.add_edge('no_evidence',END)
    return g.compile()



graph=make_graph()



@trace("chat",process_inputs=lambda i:{'question':i['question'],'history_turns':len(i.get('history') or [])})
def chat(p,question,history=None,emit=None):
    r=graph.invoke({'principal':p,'question':question,'history':history or []},config={'run_name':'hound_ai_graph','configurable':{'emit':emit}})
    return {'answer':r['answer'],'sources':r.get('sources',[]),'status':r.get('status','answered')}
