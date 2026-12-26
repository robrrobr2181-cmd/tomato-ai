const sb=supabase.createClient(CONFIG.url,CONFIG.anonKey), app=document.getElementById("app");
const $=id=>document.getElementById(id);
const esc=v=>String(v??"–").replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`);
const card=(t,h)=>`<div class="card"><h3>${t}</h3>${h}</div>`;
const table=r=>r.length?`<table><tr>${Object.keys(r[0]).map(k=>`<th>${esc(k)}</th>`).join("")}</tr>${r.map(x=>`<tr>${Object.values(x).map(v=>`<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</table>`:"<p>No data yet.</p>";
const btn=(act,id,label)=>`<button data-act="${act}" data-id="${esc(id)}">${label}</button>`;
let token="",picked="",notice="";
async function api(path,method="GET",body,auth=token){
  const r=await fetch(path,{method,headers:{Authorization:"Bearer "+auth,"Content-Type":"application/json"},body:body&&JSON.stringify(body)});
  if(!r.ok)throw new Error(r.status+" "+(await r.text()).slice(0,300));
  return r.json();
}
async function render(){
  const page=location.hash, {data:{session}}=await sb.auth.getSession(); token=session?.access_token||"";
  if(page!=="#team"&&page!=="#admin"){app.innerHTML="<h1>One Gateway. Every AI. Total Control.</h1><p>Choose Team or Admin to sign in.</p>";return}
  if(!session){app.innerHTML=card("Sign in",`<input id="email" placeholder="Email"><input id="pw" type="password" placeholder="Password">${btn("login","","Sign in")}<p id="msg"></p>`);return}
  try{app.innerHTML=(page==="#team"?await team():await admin())+btn("logout","","Sign out")}
  catch(e){app.innerHTML=card("Could not load",`<p>${esc(e.message)}</p>${btn("reload","","Retry")}${btn("logout","","Sign out")}`)}
}
async function team(){
  const d=await api("/api/me"), t=d.team;
  return `<h2>${esc(t.name)}</h2><pre>${esc(notice||" ")}</pre>`
  +card("Usage",table([{budget_used_inr:t.used_inr,budget_inr:t.budget_inr,tokens:t.used_tokens,token_budget:t.token_budget,...d.summary,cache_hits:d.cache.hit}]))
  +card("API keys",btn("mykey","","Create key")+d.keys.map(k=>`<p>${esc(k.id.slice(0,8))} ${k.revoked?"revoked":btn("revoke",k.id,"Revoke")}</p>`).join(""))
  +card("Playground",`<input id="key" type="password" placeholder="Team API key"><textarea id="prompt" placeholder="Prompt"></textarea>${btn("send","","Send")}<pre id="out"></pre>`)
  +card("Provider usage",table(d.providers))+card("Request history",table(d.recent));
}
async function admin(){
  const base="/api/admin/console", d=await api(base);
  let html=`<h2>Admin</h2><pre>${esc(notice||" ")}</pre>`
  +card("New team",`<input id="tname" placeholder="Team name"><input id="rpm" type="number" value="60" title="Requests per minute"><input id="budget" type="number" value="100" title="Budget INR"><input id="topics" placeholder="Blocked topics, comma-separated">${btn("newteam","","Create team")}`)
  +card("Teams",`<input id="member" placeholder="Member email">`+d.teams.map(t=>`<p><b>${esc(t.name)}</b> ₹${esc(t.used_inr)}/${esc(t.budget_inr)} ${btn("key",t.id,"New key")}${btn("member",t.id,"Add member")}${btn("manage",t.id,"Manage")}</p>`).join(""));
  if(picked){const x=await api(`${base}/teams/${picked}`);
    html+=card("Manage team",x.keys.map(k=>`<p>${esc(k.id.slice(0,8))} ${k.revoked?"revoked":btn("akill",k.id,"Revoke")}</p>`).join("")
    +btn("clear",picked,"Clear cache")+`<input id="pname" placeholder="Prompt name"><textarea id="tpl" placeholder="Template, e.g. Answer: {{question}}"></textarea>${btn("prompt",picked,"Save prompt version")}`+table(x.prompts)+table(x.results))}
  return html+card("System health",table([d.health]))+card("Spending by team",table(d.spend))+card("Request traces",table(d.recent))+card("Audit log",table(d.audit));
}
const teams="/api/admin/console/teams/";
const actions={
  login:async()=>{const {error}=await sb.auth.signInWithPassword({email:$("email").value,password:$("pw").value});if(error){$("msg").textContent=error.message;return false}},
  logout:()=>{picked=notice="";return sb.auth.signOut()},
  reload:()=>{},
  mykey:async()=>{notice="Copy now, shown once: "+(await api("/api/me/keys","POST")).api_key},
  revoke:id=>api("/api/me/keys/"+id,"DELETE"),
  send:async()=>{$("out").textContent="Waiting…";const d=await api("/v1/chat/completions","POST",{model:"auto",messages:[{role:"user",content:$("prompt").value}]},$("key").value);
    $("out").textContent=d.choices[0].message.content+"\n\nUsage: "+JSON.stringify(d.usage);return false},
  newteam:()=>api("/api/admin/console/teams","POST",{name:$("tname").value,rpm:+$("rpm").value,budget_inr:+$("budget").value,blocked_topics:$("topics").value.split(",")}),
  key:async id=>{notice="Copy now, shown once: "+(await api(teams+id+"/keys","POST")).api_key},
  member:id=>api(teams+id+"/members","POST",{email:$("member").value}),
  manage:id=>{picked=id},
  akill:id=>api(`${teams}${picked}/keys/${id}`,"DELETE"),
  clear:id=>api(teams+id+"/cache","DELETE"),
  prompt:id=>api(teams+id+"/prompts","POST",{name:$("pname").value,template:$("tpl").value}),
};
app.addEventListener("click",async e=>{const b=e.target.closest("button");if(!b)return;b.disabled=true;
  try{if(await actions[b.dataset.act](b.dataset.id)!==false)await render()}
  catch(err){alert(err.message)}finally{b.disabled=false}});
addEventListener("hashchange",()=>{notice="";render()});
render();
