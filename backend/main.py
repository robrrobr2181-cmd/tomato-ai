import os,json,time,uuid,hmac,hashlib,secrets,random,asyncio
from contextlib import asynccontextmanager
import asyncpg,httpx,redis.asyncio as redis
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import JSONResponse,StreamingResponse
from guard import redact
from agent import run_agent
import cache
from registry import router,render
from checks import cache_parts,check_schema,schema_error
E=os.environ.get
PROVIDERS={"gemini":("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions","GEMINI"),
           "groq":("https://api.groq.com/openai/v1/chat/completions","GROQ")}
def models(p): return [m.strip() for m in E(PROVIDERS[p][1]+"_MODELS","").split(",") if m.strip()]
breaker,latency,tasks={},{},set()
db=rd=http=None

@asynccontextmanager
async def life(app):
    global db,rd,http
    if len(E("KEY_HASH_SECRET",""))<32: raise RuntimeError("Set KEY_HASH_SECRET (32+ chars)")
    db=await asyncpg.create_pool(E("DATABASE_URL"),statement_cache_size=0,min_size=1,max_size=4)
    rd=redis.from_url(E("REDIS_URL","redis://redis:6379"))
    http=httpx.AsyncClient(timeout=float(E("TIMEOUT","30")))
    app.state.db,app.state.rd=db,rd
    yield
    await http.aclose(); await db.close(); await rd.aclose()
app=FastAPI(title="Tomato AI",lifespan=life)
digest=lambda k:hmac.new(E("KEY_HASH_SECRET").encode(),k.encode(),hashlib.sha256).hexdigest()

def eval_guard(r):
    if E("ENABLE_EVAL_ENDPOINTS","false").lower()=="true": return
    t=E("ADMIN_TOKEN","")
    if not t or not hmac.compare_digest(r.headers.get("x-admin-token","").encode(),t.encode()):
        raise HTTPException(403,"Evaluation endpoints disabled")

@app.post("/api/eval/team")
async def team(r:Request):
    eval_guard(r)
    raw=await r.body()
    try:
        b=json.loads(raw) if raw else {}
        rpm=int(b.get("rpm",60)); budget=float(b.get("budget_inr",100))
        topics=[str(x) for x in b.get("blocked_topics",[])]
        assert rpm>0 and 0<=budget<1e9
    except Exception: raise HTTPException(400,"Invalid body")
    key="tom_"+secrets.token_urlsafe(32)
    async with db.acquire() as c, c.transaction():
        tid=await c.fetchval("insert into teams(name,rpm,budget_inr,blocked_topics) values('eval',$1,$2,$3) returning id",rpm,budget,topics)
        await c.execute("insert into api_keys(team_id,key_hash) values($1,$2)",tid,digest(key))
    return {"api_key":key}

@app.get("/api/eval/providers")
async def providers(r:Request):
    eval_guard(r)
    return {"providers":list(PROVIDERS)}

def candidates(model,policy):
    order=[p.strip() for p in E("ORDER_"+policy.upper(),"groq,gemini").split(",") if p.strip() in PROVIDERS]
    if policy=="fastest": order.sort(key=lambda p:latency.get(p,0))
    if model!="auto": order.sort(key=lambda p:model not in models(p))
    if model!="auto" and not any(model in models(p) for p in PROVIDERS):
        raise HTTPException(400,"Model is not on the allowlist")
    # fallback providers use their own first approved model
    return [(p,model if model in models(p) else models(p)[0]) for p in order if models(p) and E(PROVIDERS[p][1]+"_API_KEY")]

async def call(cands,body,chaos):
    for i,(p,m) in enumerate(cands):
        if chaos==f"fail-provider={p}": continue
        fails,until=breaker.get(p,(0,0))
        if time.time()<until: continue
        url,pre=PROVIDERS[p]
        for attempt in range(2):
            start=time.time()
            try:
                req=http.build_request("POST",url,json={**body,"model":m},headers={"Authorization":"Bearer "+E(pre+"_API_KEY")})
                res=await http.send(req,stream=True)
                if res.status_code==200:
                    breaker[p]=(0,0); latency[p]=time.time()-start
                    return res,p,m,i>0
                await res.aclose()
                retry=res.status_code==429 or res.status_code>=500
            except httpx.HTTPError: retry=True
            if not retry: break
            if attempt==0: await asyncio.sleep(.2+random.random()*.3)
        fails+=1
        breaker[p]=(fails,time.time()+30 if fails>=3 else 0)
    raise HTTPException(502,"No approved provider is available")

async def settle(team_id,rid,p,m,res_t,res_c,usage):
    i=(usage or {}).get("prompt_tokens"); o=(usage or {}).get("completion_tokens")
    total=res_t if i is None else i+(o or 0)
    cost=total/1000*float(E("INR_PER_1K","0.05"))
    async with db.acquire() as c, c.transaction():
        await c.execute("update teams set used_tokens=used_tokens+$2,used_inr=used_inr+$3::float8::numeric where id=$1",team_id,total-res_t,cost-res_c)
        if p: await c.execute("insert into usage_ledger(team_id,request_id,provider,model,input_tokens,output_tokens,cost_inr) values($1,$2,$3,$4,$5,$6,$7::float8::numeric)",team_id,rid,p,m,i,o,cost)

def trace(**t):
    async def push():
        try: await rd.lpush("traces",json.dumps(t,default=str))
        except Exception: pass
    x=asyncio.create_task(push()); tasks.add(x); x.add_done_callback(tasks.discard)

@app.post("/v1/chat/completions")
async def chat(r:Request):
    key=r.headers.get("authorization","").removeprefix("Bearer ")
    t=await db.fetchrow("select t.*,k.id key_id from api_keys k join teams t on t.id=k.team_id where k.key_hash=$1 and not k.revoked",digest(key))
    if not t: raise HTTPException(401,"Invalid API key")
    slot=f"rpm:{t['key_id']}:{int(time.time()//60)}"
    n=await rd.incr(slot); await rd.expire(slot,120)
    if n>t["rpm"]: raise HTTPException(429,"Rate limit exceeded")
    try:
        body=await r.json()
        if "prompt" in body: body["messages"]=await render(db,t["id"],body["prompt"])+body.get("messages",[])
        msgs=redact(body["messages"]); assert isinstance(msgs,list) and msgs
        limit=min(int(body.get("max_tokens") or 1024),4096); assert limit>0
    except HTTPException: raise
    except Exception: raise HTTPException(400,"Invalid request")
    text=json.dumps(msgs,ensure_ascii=False).lower()
    if any(x.lower() in text for x in t["blocked_topics"] if x): raise HTTPException(400,"Blocked topic")
    allowed={"tools","tool_choice","temperature","top_p","stop","stream","response_format"}
    out={k:v for k,v in body.items() if k in allowed}
    out.update(messages=msgs,max_tokens=limit)
    schema=None
    rf=body.get("response_format")
    if isinstance(rf,dict) and rf.get("type")=="json_schema":
        if out.get("stream"): raise HTTPException(400,"json_schema is not supported with streaming")
        try: schema=rf["json_schema"]["schema"]; check_schema(schema)
        except Exception: raise HTTPException(400,"Invalid JSON schema")
        out["response_format"]={"type":"json_object"}
        out["messages"]=[{"role":"system","content":"Reply only with JSON matching this schema: "+json.dumps(schema)}]+msgs
    if out.get("stream"): out["stream_options"]={"include_usage":True}
    model=body.get("model","auto"); variant="A"
    ab=E("AB_MODEL","")
    if model=="auto" and any(ab in models(p) for p in PROVIDERS) and random.random()*100<float(E("AB_PERCENT","0")):
        model,variant=ab,"B"
    cands=candidates(model,t["policy"])
    parts=None if variant=="B" or r.headers.get("x-tomato-no-cache") else cache_parts(body,out); vec=None
    if parts:
        try:
            vec=await cache.embed(parts[1])
            hit=await cache.lookup(db,t["id"],parts[0],vec)
            await rd.incr(f"cache:{t['id']}:{'hit' if hit else 'miss'}")
        except Exception as e: hit=None; print("cache read failed:",type(e).__name__)
        if hit:
            hid=uuid.uuid4()
            hit["usage"]={"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}
            trace(request_id=hid,team_id=t["id"],status=200,latency_ms=0,cache_hit=True)
            return JSONResponse(hit,headers={"x-request-id":str(hid),"x-tomato-cache":"hit"})
    res_t=len(json.dumps(out).encode())+limit
    res_c=res_t/1000*float(E("INR_PER_1K","0.05"))
    if not await db.fetchval("select reserve_budget($1,$2,$3::float8::numeric)",t["id"],res_t,res_c):
        raise HTTPException(429,"Team budget exceeded")
    rid=uuid.uuid4(); start=time.time()
    try: res,p,m,fb=await call(cands,out,r.headers.get("x-tomato-chaos",""))
    except BaseException:
        await settle(t["id"],rid,None,None,res_t,res_c,{"prompt_tokens":0})
        trace(request_id=rid,team_id=t["id"],status=502,latency_ms=int((time.time()-start)*1000))
        raise
    async def done(usage,status=200):
        await settle(t["id"],rid,p,m,res_t,res_c,usage)
        trace(request_id=rid,team_id=t["id"],provider=p,model=m,fallback=fb,status=status,latency_ms=int((time.time()-start)*1000))
    head={"x-request-id":str(rid),"x-tomato-provider":p,"x-tomato-variant":variant}
    sm=E("SHADOW_MODEL","")
    if sm and random.random()*100<float(E("SHADOW_PERCENT","0")):
        x=asyncio.create_task(shadow(sm,out)); tasks.add(x); x.add_done_callback(tasks.discard)
    if not out.get("stream"):
        usage=None
        try:
            await res.aread(); data=res.json(); usage=data.get("usage")
        finally:
            await res.aclose(); await done(usage)
        msg=data["choices"][0]["message"]
        if schema is not None and not msg.get("tool_calls"):
            err=schema_error(msg.get("content") or "",schema)
            if err:
                data=await repair(t,cands,out,msg.get("content") or "",err,schema)
                msg=data["choices"][0]["message"]
                head["x-tomato-repaired"]="true"
        if vec and data["choices"][0].get("finish_reason")=="stop" and not msg.get("tool_calls"):
            try: await cache.store(db,t["id"],parts[0],vec,redact(data))
            except Exception as e: print("cache write failed:",type(e).__name__)
        return JSONResponse(data,headers=head)
    async def stream():
        usage=None
        try:
            async for line in res.aiter_lines():
                if line.startswith("data: {"):
                    try: usage=json.loads(line[6:]).get("usage") or usage
                    except ValueError: pass
                yield line+"\n"
        finally:
            await res.aclose(); await done(usage)
    return StreamingResponse(stream(),media_type="text/event-stream",headers=head)

async def repair(t,cands,out,bad,err,schema):
    """One repair attempt, budgeted like any other call."""
    body={**out,"messages":out["messages"]+[{"role":"assistant","content":redact(bad)},
          {"role":"user","content":redact(f"That was invalid: {err}. Return corrected JSON only.")}]}
    res_t=len(json.dumps(body).encode())+body["max_tokens"]
    res_c=res_t/1000*float(E("INR_PER_1K","0.05"))
    if not await db.fetchval("select reserve_budget($1,$2,$3::float8::numeric)",t["id"],res_t,res_c):
        raise HTTPException(429,"Team budget exceeded")
    rid=uuid.uuid4(); p=m=usage=None
    try:
        res,p,m,_=await call(cands,body,"")
        try: await res.aread(); data=res.json(); usage=data.get("usage")
        finally: await res.aclose()
    finally:
        await settle(t["id"],rid,p,m,res_t,res_c,usage if p else {"prompt_tokens":0})
    if schema_error(data["choices"][0]["message"].get("content") or "",schema):
        raise HTTPException(502,"Model output failed schema validation after one repair")
    return data

async def team_of(r):
    key=r.headers.get("authorization","").removeprefix("Bearer ")
    tid=await db.fetchval("select team_id from api_keys where key_hash=$1 and not revoked",digest(key))
    if not tid: raise HTTPException(401,"Invalid API key")
    return tid

@app.delete("/v1/cache")
async def cache_clear(r:Request):
    await db.execute("delete from semantic_cache where team_id=$1",await team_of(r))
    return {"cleared":True}

@app.get("/v1/cache/stats")
async def cache_stats(r:Request):
    tid=await team_of(r)
    return {k:int(await rd.get(f"cache:{tid}:{k}") or 0) for k in("hit","miss")}

app.state.team_of=team_of
app.include_router(router)

async def find_order(oid):
    row=await db.fetchrow("""select order_id,item,amount_inr::float amount_inr,status,refunded,
      floor(extract(epoch from now()-delivered_at)/86400)::int delivered_days from refund_orders where order_id=$1""",oid)
    return dict(row) if row else None

@app.post("/v1/agents/refund")
async def refund(r:Request):
    tid=await team_of(r)
    try: message=str((await r.json())["message"])[:2000]; assert message.strip()
    except Exception: raise HTTPException(400,"Send {\"message\": \"...\"}")
    head={k:r.headers[k] for k in("authorization","x-tomato-chaos") if k in r.headers}
    # LLM calls go through the gateway route, so auth, limits, budgets and redaction apply
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://gateway",timeout=150) as gw:
        async def llm(msgs,tools):
            res=await gw.post("/v1/chat/completions",headers=head,json={"model":"auto","messages":msgs,"tools":tools,"temperature":0})
            if res.status_code!=200: raise HTTPException(res.status_code,res.json().get("detail","Gateway error"))
            return res.json()["choices"][0]["message"]
        result=await run_agent(redact(message),llm,find_order)
    await db.execute("insert into refund_cases(team_id,result) values($1,$2::jsonb)",tid,json.dumps({**result,"reply":redact(result["reply"])}))
    return result

from analytics import router as analytics_router
app.include_router(analytics_router)

from portal import router as portal_router
app.state.digest=digest
app.include_router(portal_router)

from admin import router as admin_router
app.include_router(admin_router)

async def shadow(model,out):
    """Send a copy to another model. The reply is discarded; only status and latency are kept."""
    p=next((p for p in PROVIDERS if model in models(p)),None)
    if not p: return
    url,pre=PROVIDERS[p]; start=time.time()
    body={k:v for k,v in out.items() if k not in("stream","stream_options")}
    try: status=(await http.post(url,json={**body,"model":model},headers={"Authorization":"Bearer "+E(pre+"_API_KEY")})).status_code
    except httpx.HTTPError: status=0
    await rd.lpush("shadow",json.dumps({"model":model,"status":status,"latency_ms":int((time.time()-start)*1000)}))
    await rd.ltrim("shadow",0,199)
