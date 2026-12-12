// Demo sign-in. The server sets an HttpOnly session cookie; no token is stored in the browser.
const $=id=>document.getElementById(id);
const oneClick=document.querySelector('.demo-note').dataset.oneClick==='true';
document.querySelectorAll('[data-user]').forEach(b=>b.onclick=async()=>{
  if(!oneClick){$('username').value=b.dataset.user;$('password').focus();return}
  // One-click demo sign-in (DEMO_LOGIN=true): the server starts the session, no password involved.
  $('loginError').textContent='';b.disabled=true;
  try{const res=await fetch('/auth/demo/'+b.dataset.user,{method:'POST'});
    if(res.ok){location.href='/';return}
    const data=await res.json().catch(()=>({}));$('loginError').textContent=typeof data.detail==='string'?data.detail:'Demo sign-in failed.'}
  catch{$('loginError').textContent='Could not reach the server.'}
  finally{b.disabled=false}
});
$('loginForm').onsubmit=async e=>{
  e.preventDefault();$('loginError').textContent='';
  const btn=e.submitter;btn.disabled=true;
  try{
    const res=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({username:$('username').value,password:$('password').value})});
    if(res.ok){location.href='/';return}
    const data=await res.json().catch(()=>({}));
    $('loginError').textContent=res.status===401?'Incorrect username or password.':(data.detail&&typeof data.detail==='string'?data.detail:'Sign-in failed. Try again.');
  }catch{$('loginError').textContent='Could not reach the server.'}
  finally{btn.disabled=false}
};
