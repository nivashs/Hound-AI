from app.observability import trace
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


def retrieve(s):
    p=s['principal']
    # Include the most recent user question for short follow-ups such as 'summarize that'.
    prior_questions=[m['content'] for m in s.get('history',[]) if m['role']=='user']
    query=(prior_questions[-1]+'\nFollow-up: '+s['question']) if prior_questions else s['question']
    hits=search(p.tenant,embed(query,'query'),p.groups,p.subject)
    hits=[h for h in hits if h['score']>=settings().min_relevance]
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
