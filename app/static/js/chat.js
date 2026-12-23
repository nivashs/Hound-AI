// Knowledge chat. Uses the helpers from app.js ($, request, api, toast, view, VIEWS) and markdown.js (el, renderMarkdown).
// Conversation identifier for this browser tab, not an authentication token.
const saved=sessionStorage.getItem('hound_conversation_id');
let conversationId=saved||crypto.randomUUID();
sessionStorage.setItem('hound_conversation_id',conversationId);
let waiting=null; // the AbortController of the question being answered, or null
const scroller=$('chatScroll'),box=$('question');

// --- Scrolling: never pull the reader away from something they scrolled up to read. ---
const nearBottom=()=>scroller.scrollHeight-scroller.scrollTop-scroller.clientHeight<120;
const motion=()=>matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth';
const toLatest=()=>scroller.scrollTo({top:scroller.scrollHeight,behavior:motion()});
// Keep a question at the top of the view while its answer grows below it, so it reads from the first line down.
// Until there is enough text to fill the view this simply shows the latest line. Any scroll by the reader ends it.
function follow(question){
  let at=null;
  return ()=>{if(at!==null&&Math.abs(scroller.scrollTop-at)>4)return;
    scroller.scrollTop+=question.getBoundingClientRect().top-scroller.getBoundingClientRect().top-20;at=scroller.scrollTop}}
const updateJump=()=>$('jumpLatest').classList.toggle('show',!nearBottom());
scroller.addEventListener('scroll',updateJump,{passive:true});
new ResizeObserver(updateJump).observe($('messages'));
$('jumpLatest').onclick=toLatest;

function addMessage(kind,...content){const n=el('div','message '+kind);n.append(...content);$('messages').append(n);return n}

function addAnswer(text,sources=[]){
  const panel=sources.length?sourceList(sources):null,body=el('div','answer');
  body.append(renderMarkdown(text,n=>{
    const s=sources.find(x=>x.index===n);if(!s)return null;
    const b=el('button','cite',n);b.type='button';b.title=`${s.title}, page ${s.page}`;b.setAttribute('aria-label',`Source ${n}: ${b.title}`);
    b.onclick=()=>panel.reveal(n);return b}));
  const msg=addMessage('assistant',body);
  if(panel)msg.append(panel.root);
  msg.append(actions(text,panel!==null));
  return msg;
}

function sourceList(sources){
  const root=el('details','sources');root.append(el('summary','',`${sources.length} source${sources.length>1?'s':''}`));
  const items=new Map(sources.map(s=>{
    const d=el('details','source'),title=el('summary');
    title.append(el('span','source-no',s.index),el('span','source-title',s.title),el('span','source-page',`page ${s.page}`));
    d.append(title,el('p','',s.unavailable?'This document is no longer available.':s.excerpt+(s.excerpt.length>=320?'…':'')));root.append(d);return [s.index,d]}));
  return {root,reveal(n){const d=items.get(n);root.open=d.open=true;d.scrollIntoView({block:'nearest',behavior:motion()});d.querySelector('summary').focus({preventScroll:true})}};
}

function actions(text,rateable){
  const row=el('div','message-actions'),copy=el('button','','Copy');copy.type='button';
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(text);copy.textContent='Copied'}catch{copy.textContent='Copy failed'}setTimeout(()=>copy.textContent='Copy',1600)};
  row.append(copy);
  if(rateable){
    const votes=[['Helpful',1],['Not helpful',-1]].map(([label,rating])=>{const b=el('button','',label);b.type='button';
      b.onclick=async()=>{votes.forEach(v=>v.disabled=true);
        try{await api('/api/feedback',{method:'POST',body:JSON.stringify({rating})});b.classList.add('chosen');toast('Thanks for the feedback')}
        catch(e){votes.forEach(v=>v.disabled=false);toast(e.message)}};return b});
    row.append(...votes);
  }
  return row;
}

function addError(message,retry){
  const n=addMessage('error',el('p','',message));n.setAttribute('role','alert');
  if(retry){const b=el('button','','Try again');b.type='button';b.onclick=()=>{if(waiting)return toast('Wait for the current answer, or stop it first.');n.remove();retry()};n.append(b)}
  return n;
}

// --- Asking ---
// Yields the events of one answer: {type:'delta',text} pieces, then {type:'done',...} or {type:'error',detail}.
async function* streamAnswer(question,signal){
  const res=await request('/api/chat/stream',{method:'POST',signal,body:JSON.stringify({question,conversation_id:conversationId})});
  const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();let buffer='';
  for(;;){const {value,done}=await reader.read();if(done)return;
    const events=(buffer+value).split('\n\n');buffer=events.pop();
    for(const e of events)yield JSON.parse(e.slice('data: '.length))}
}

// Close bold and code that is still being written on the last line, so its markers don't flash up as text.
function closeOpenMarks(text){
  const lines=text.split('\n'),last=lines.at(-1);
  if(lines.filter(l=>FENCE.test(l)).length%2)return text; // inside a code block
  if(last.split('`').length%2===0)return text+'`';
  return last.split('**').length%2===0&&/(?<![\w*])\*\*\S/.test(last)?text.trimEnd()+'**':text;
}

async function ask(question,asked=addMessage('user',question)){
  const mine=waiting=new AbortController(),keepUp=follow(asked);refreshSend();
  let shown=addMessage('loading',el('span','dots'),'Searching your documents'),text='',drawn=0,frame=0,result=null;
  shown.firstChild.append(el('i'),el('i'),el('i'));
  const replace=node=>{shown.remove();shown=node;keepUp()};
  // Text arrives in lumps of a few hundred characters; reveal each lump over about a second.
  const draw=()=>{const left=text.length-drawn;drawn+=motion()==='auto'?left:Math.min(left,Math.max(3,Math.ceil(left/18)));
    const body=el('div','answer');body.append(renderMarkdown(closeOpenMarks(text.slice(0,drawn)),n=>el('span','cite',n)));
    replace(addMessage('assistant',body));frame=drawn<text.length?requestAnimationFrame(draw):0};
  $('messages').setAttribute('aria-busy','true');keepUp();
  let failure=null;
  try{
    for await(const e of streamAnswer(question,mine.signal)){
      if(e.type==='delta'){text+=e.text;frame||=requestAnimationFrame(draw)}
      else if(e.type==='done')result=e;
      else failure=Error(e.detail);
    }
    if(!result&&!failure)failure=Error('The answer was cut off.');
  }catch(err){failure=err.status?err:Error('Could not reach the server. Check your connection.')}
  cancelAnimationFrame(frame);
  if(waiting!==mine)return; // a new conversation was started; its state is not ours to touch
  waiting=null;$('messages').removeAttribute('aria-busy');
  if(result){
    const msg=addAnswer(result.answer,result.sources);
    if(result.status==='pending_approval'&&VIEWS.includes('approval')){const b=el('button','','Review approval request');b.type='button';b.onclick=()=>view('approval');msg.append(b)}
    replace(msg);
  }else if(mine.signal.aborted){
    const msg=text?addAnswer(text):addMessage('assistant');msg.append(el('p','stopped','You stopped this answer.'));replace(msg);
  // A 4xx is about the question itself (for example the input guardrail), so sending it again can't help.
  }else{
    const partial=text?addAnswer(text):null;
    replace(addError(failure.message,failure.status>=400&&failure.status<500?null:()=>{partial?.remove();$('messages').append(asked);ask(question,asked)}));
  }
  refreshSend();
}

const MIN_QUESTION=3; // same minimum as the API's Ask model
const refreshSend=()=>{$('send').disabled=!!waiting||box.value.trim().length<MIN_QUESTION;$('send').hidden=!!waiting;$('stop').hidden=!waiting};
$('stop').onclick=()=>{waiting?.abort();box.focus()};
const fitBox=()=>{box.style.height='auto';box.style.height=box.scrollHeight+'px'};
box.oninput=()=>{fitBox();refreshSend()};
// Enter is also used to pick a word in Tamil, Chinese or Japanese input: isComposing, or keyCode 229 in Safari.
box.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();$('chatForm').requestSubmit()}};
$('chatForm').onsubmit=e=>{e.preventDefault();if($('send').disabled)return;const q=box.value.trim();box.value='';fitBox();ask(q)};

$('newChat').onclick=()=>{
  const old=waiting;waiting=null;old?.abort();$('messages').removeAttribute('aria-busy');conversationId=crypto.randomUUID();sessionStorage.setItem('hound_conversation_id',conversationId);
  $('messages').replaceChildren();refreshSend();box.focus()};

// After a reload, show the conversation the server still remembers.
async function restore(){
  const id=conversationId;
  try{const {messages}=await api(`/api/conversations/${id}/messages`);
    if(id!==conversationId||$('messages').childElementCount)return;
    messages.forEach(m=>m.role==='user'?addMessage('user',m.content):addAnswer(m.content,m.sources));
    scroller.scrollTop=scroller.scrollHeight;
  }catch(e){toast('Could not load the earlier messages')}
}
if(saved)restore();
refreshSend();fitBox();

$('aboutBtn').onclick=()=>$('aboutDialog').showModal();$('aboutClose').onclick=()=>$('aboutDialog').close();
// Test: check the API and database are reachable. Calls only the health endpoints, no models.
$('testBtn').onclick=async()=>{
  const check=async path=>{try{const r=await fetch(path);return r.ok?'OK':`failed (HTTP ${r.status})`}catch{return 'unreachable'}};
  const [server,db]=await Promise.all([check('/health/live'),check('/health/ready')]);
  $('testResult').textContent=`API server: ${server} · Database: ${db}`};
