// Hound-AI dashboard. The signed-in role comes from the server (data-role); tabs the role
// cannot use are not rendered, and the API enforces the same rules with 403s. The chat itself is in chat.js.
const $=id=>document.getElementById(id);
const ROLE=document.body.dataset.role;
const toast=msg=>{const el=$('toast');el.textContent=msg;el.style.display='block';setTimeout(()=>el.style.display='none',4000)};
// request() returns the response once it is OK and throws an Error with .status otherwise; api() also reads its JSON.
const request=async(path,options={})=>{const res=await fetch(path,{...options,headers:{'Content-Type':'application/json',...(options.headers||{})}});
  if(res.status===401){location.href='/login';throw Error('Session expired')}
  if(!res.ok){const {detail}=await res.json().catch(()=>({}));throw Object.assign(Error(typeof detail==='string'?detail:`Request failed (HTTP ${res.status})`),{status:res.status})}
  return res};
const api=async(path,options)=>(await request(path,options)).json();
const VIEWS=['chat','docs','approval','admin'].filter(x=>$(x+'Tab'));
function view(name){if(!VIEWS.includes(name))return;document.body.dataset.view=name;VIEWS.forEach(x=>{$(x+'View').classList.toggle('hidden',x!==name);$(x+'Tab').classList.toggle('active',x===name)});$('heading').textContent={chat:'Knowledge chat',docs:'Document management',approval:'Approval requests',admin:'Operational overview'}[name];if(name==='docs')loadDocs();if(name==='admin')loadMetrics();if(name==='approval')loadApprovals()}
VIEWS.forEach(x=>$(x+'Tab').onclick=()=>view(x));if($('refreshApprovals'))$('refreshApprovals').onclick=loadApprovals;
$('signOut').onclick=async()=>{await fetch('/auth/logout',{method:'POST'});sessionStorage.removeItem('hound_conversation_id');location.href='/login'};
// Theme: the inline script in index.html applies the saved theme (light by default) before first paint.
$('themeToggle').onclick=()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;localStorage.setItem('hound_theme',t)};
async function loadDocs(){try{const r=await api('/api/documents');if(!r.documents.length){$('docs').textContent='No documents yet.';return}
  $('docs').replaceChildren(...r.documents.map(d=>{const row=document.createElement('div');row.className='doc-row';const title=document.createElement('span');title.textContent=`${d.title} — ${d.status!=='retired'?d.status:deleting.has(d.id)?'being deleted':'not fully deleted'} (v${d.current_version})`;
    const teachersOnly=!(d.allowed_groups||[]).includes('student');const badge=document.createElement('span');badge.className='audience '+(teachersOnly?'teachers':'everyone');badge.textContent=teachersOnly?'Teachers only':'Everyone';
    const side=document.createElement('div');side.className='doc-side';side.append(badge);if(d.can_delete)side.append(deleteButton(d));row.append(title,side);return row}))}catch(e){$('docs').textContent=e.message}}
const deleting=new Set(); // ids, so that redrawing the list keeps their buttons disabled
function deleteButton(d){const b=document.createElement('button');b.type='button';b.className='reject-button';b.disabled=deleting.has(d.id);b.textContent=b.disabled?'Deleting...':'Delete';b.setAttribute('aria-label',`Delete ${d.title}`);
  b.onclick=async()=>{if(!confirm(`Delete "${d.title}"? The chat will stop using it and the file will be removed. This can't be undone.`))return;
    deleting.add(d.id);b.disabled=true;b.textContent='Deleting...';try{await api(`/api/documents/${d.id}`,{method:'DELETE'});toast('Document deleted')}catch(e){toast(e.message)}deleting.delete(d.id);await loadDocs()};return b}
async function loadMetrics(){try{$('metrics').textContent=JSON.stringify(await api('/api/admin/metrics'),null,2);$('guardrailMetrics').textContent=JSON.stringify(await api('/api/admin/guardrails'),null,2)}catch(e){$('metrics').textContent=e.message}}
if($('uploadForm'))$('uploadForm').onsubmit=async e=>{e.preventDefault();const f=$('file').files[0];if(!f)return;if(f.size>10485760){toast('Maximum file size is 10 MB');return}try{const r=await api('/api/documents/uploads',{method:'POST',body:JSON.stringify({filename:f.name,audience:$('audience').value})});const up=await fetch(r.upload_url,{method:'PUT',headers:r.headers,body:f});if(!up.ok)throw Error('S3 upload failed');toast('Uploaded to S3. Processing document now...');await api('/api/documents/complete',{method:'POST',body:JSON.stringify({document_id:r.document_id})});toast('Document indexed in Pinecone!');loadDocs()}catch(err){toast(err.message)}};

// Admin approval workflow. DOM nodes use textContent (never untrusted innerHTML).
async function loadApprovals(){
  const root=$('approvalList');root.textContent='Loading approvals...';
  try{
    const response=await api('/api/approvals');
    if(!Array.isArray(response.approvals)) throw Error('Unexpected API response: approvals list missing');
    const approvals=response.approvals;
    const pending=approvals.filter(a=>String(a.status).trim().toLowerCase()==='pending').length;
    $('approvalSummary').textContent=`${pending} pending · ${approvals.length} total (most recent 100)`;
    root.replaceChildren();
    if(!approvals.length){root.textContent='No approval requests yet. Try asking the chatbot to delete a document.';return}
    for(const a of approvals){
      const card=document.createElement('article');card.className='approval-card';
      const header=document.createElement('div');header.className='approval-header';
      const title=document.createElement('strong');title.textContent=a.question;
      const badge=document.createElement('span');badge.className='approval-status '+a.status;badge.textContent=a.status;
      header.append(title,badge);card.append(header);
      const meta=document.createElement('p');meta.textContent=`Requested by ${a.requester} · ${new Date(a.created_at).toLocaleString()}`;card.append(meta);
      if(String(a.status).trim().toLowerCase()==='pending'){
        const actions=document.createElement('div');actions.className='approval-actions';
        for(const [label,approve] of [['Approve',true],['Reject',false]]){
          const button=document.createElement('button');button.textContent=label;button.className=approve?'approve-button':'reject-button';
          button.onclick=async()=>{
            const decision=approve?'approve':'reject';
            if(!confirm(`Are you sure you want to ${decision} this request? This records a decision only and does not execute the requested action.`))return;
            button.disabled=true;
            try{const r=await api(`/api/approvals/${encodeURIComponent(a.id)}/decision`,{method:'POST',body:JSON.stringify({approve})});toast(`Request ${r.status}. No action executed.`);await loadApprovals()}
            catch(e){toast(e.message);button.disabled=false}
          };
          actions.append(button);
        }
        card.append(actions);
      }else{
        const info=document.createElement('p');info.textContent=`Reviewed by ${a.reviewer||'unknown'} · ${a.reviewed_at?new Date(a.reviewed_at).toLocaleString():''} · No action executed`;card.append(info);
      }
      root.append(card);
    }
  }catch(e){root.textContent=`Unable to load approvals: ${e.message}. Check /api/approvals and your Uvicorn terminal.`;console.error('Approvals loading failed:',e)}
}
