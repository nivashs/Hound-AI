// Documents page: upload, search, pages and delete. Uses the helpers from app.js ($, api, toast) and markdown.js (el).
const PAGE_SIZE=10;
const STATUS={pending:'Upload not finished',processing:'Processing',failed:'Failed: not used by the chat',retired:'Not fully deleted'};
const deleting=new Set(); // ids, so that redrawing the list keeps their buttons disabled
let docsPage=1,docsRequest=0;

async function loadDocs(){
  const mine=++docsRequest,q=$('docSearch').value.trim();
  try{
    const r=await api('/api/documents?'+new URLSearchParams({page:docsPage,size:PAGE_SIZE,q}));
    if(mine!==docsRequest)return; // a newer search or page is on its way
    docsPage=r.page; // the server returns the last page when this one no longer exists
    const pages=Math.max(1,Math.ceil(r.total/PAGE_SIZE)),first=(docsPage-1)*PAGE_SIZE+1;
    $('docs').replaceChildren(...r.documents.map(docRow));
    if(!r.total)$('docs').append(el('li','doc-empty',q?`No documents match "${q}".`:'No documents yet. Upload the first one above.'));
    $('docCount').textContent=r.total?`${first}–${first+r.documents.length-1} of ${r.total}`:'';
    $('docPage').textContent=`Page ${docsPage} of ${pages}`;
    $('docPrev').disabled=docsPage===1;$('docNext').disabled=docsPage===pages;
    $('docPager').hidden=!r.total;
  }catch(e){if(mine===docsRequest){$('docs').replaceChildren(el('li','doc-empty',e.message));$('docPager').hidden=true}}
}

function docRow(d){
  const row=el('li','doc-row'),type=d.title.split('.').pop().toLowerCase(),canOpen=d.status==='ready'||d.status==='failed';
  const name=el(canOpen?'a':'span','doc-title',d.title);
  if(canOpen){name.href=`/documents/${d.id}`;name.target='_blank';name.rel='noopener';name.title='Open in a new tab'}
  const added=new Date(d.created_at).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'});
  const main=el('div','doc-main');main.append(name,el('div','doc-meta',`Added ${added}`));
  const side=el('div','doc-side');
  const status=deleting.has(d.id)?'Being deleted':STATUS[d.status];if(status)side.append(el('span','doc-status '+d.status,status));
  const teachersOnly=!(d.allowed_groups||[]).includes('student');
  side.append(el('span','audience '+(teachersOnly?'teachers':'everyone'),teachersOnly?'Teachers only':'Everyone'));
  if(d.can_delete)side.append(deleteButton(d));
  row.append(el('span','doc-type '+type,type),main,side);
  return row;
}

function deleteButton(d){
  const b=el('button','reject-button',deleting.has(d.id)?'Deleting...':'Delete');b.type='button';b.disabled=deleting.has(d.id);b.setAttribute('aria-label',`Delete ${d.title}`);
  b.onclick=async()=>{
    if(!confirm(`Delete "${d.title}"? The chat will stop using it and the file will be removed. This can't be undone.`))return;
    deleting.add(d.id);b.disabled=true;b.textContent='Deleting...';
    try{await api(`/api/documents/${d.id}`,{method:'DELETE'});toast('Document deleted')}catch(e){toast(e.message)}
    deleting.delete(d.id);await loadDocs()};
  return b;
}

const goTo=page=>{docsPage=page;return loadDocs()};
const turnPage=async step=>{await goTo(docsPage+step);$('docToolbar').scrollIntoView()}; // back to the top of the list
$('docPrev').onclick=()=>turnPage(-1);
$('docNext').onclick=()=>turnPage(1);
let searchTimer=0;
$('docSearch').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>goTo(1),250)};

$('uploadForm').onsubmit=async e=>{
  e.preventDefault();
  const f=$('file').files[0],button=$('uploadButton');if(!f||button.disabled)return;
  if(f.size>10485760)return toast('Maximum file size is 10 MB');
  button.disabled=true;button.textContent='Uploading...';
  try{
    const r=await api('/api/documents/uploads',{method:'POST',body:JSON.stringify({filename:f.name,audience:$('audience').value})});
    const up=await fetch(r.upload_url,{method:'PUT',headers:r.headers,body:f});if(!up.ok)throw Error('The upload failed. Try again.');
    button.textContent='Processing...';
    await api('/api/documents/complete',{method:'POST',body:JSON.stringify({document_id:r.document_id})});
    toast('Document added. The chat can use it now.');$('uploadForm').reset();$('docSearch').value='';
  }catch(err){toast(err.message)}
  button.disabled=false;button.textContent='Upload document';await goTo(1);
};
