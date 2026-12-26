import os,uuid,secrets
from typing import Literal
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field
from portal import user_id
from analytics import report,TEAMS
from registry import Version,Dataset,save_version,save_dataset
router=APIRouter(prefix="/api/admin/console")
class Team(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    policy:Literal["cheapest","fastest","best"]="cheapest"
    rpm:int=Field(60,gt=0,le=100000)
    budget_inr:float=Field(100,ge=0,lt=1e9)
    token_budget:int=Field(1000000,ge=0,lt=10**12)
    blocked_topics:list[str]=[]
async def admin(r):
    uid=await user_id(r)
    if not await r.app.state.db.fetchval("select 1 from admins where user_id=$1",uid): raise HTTPException(403,"Administrators only")
    return uid,r.app.state.db
async def audit(db,uid,action,team): await db.execute("insert into audit_logs(user_id,action,team_id) values($1,$2,$3)",uid,action,team)
VALUES="name=$2,policy=$3,rpm=$4,budget_inr=$5::float8::numeric,token_budget=$6,blocked_topics=$7"
def args(b): return (b.name,b.policy,b.rpm,b.budget_inr,b.token_budget,[t.strip() for t in b.blocked_topics if t.strip()])
@router.get("")
async def overview(r:Request):
    _,db=await admin(r); rd=r.app.state.rd
    teams=await db.fetch("select id::text,name,policy,rpm,budget_inr::float budget_inr,used_inr::float used_inr,token_budget,used_tokens,blocked_topics from teams order by created_at desc limit 200")
    logs=await db.fetch("select created_at,action,team_id::text,user_id::text from audit_logs order by id desc limit 50")
    stats=await report(db,None,7)
    stats["spend"]=[dict(x) for x in await db.fetch(TEAMS,None,7)]
    health={"database":"ok","redis":"ok" if await rd.ping() else "down","traces_waiting":await rd.llen("traces"),"evals_waiting":await rd.llen("evals")}
    for p in("GEMINI","GROQ"): health[p.lower()]="configured" if os.environ.get(p+"_API_KEY") and os.environ.get(p+"_MODELS") else "missing key or models"
    return {"teams":[dict(x) for x in teams],"audit":[dict(x) for x in logs],"health":health,**stats}
@router.post("/teams")
async def create(b:Team,r:Request):
    uid,db=await admin(r)
    tid=await db.fetchval("insert into teams(name,policy,rpm,budget_inr,token_budget,blocked_topics) values($1,$2,$3,$4::float8::numeric,$5,$6) returning id",*args(b))
    await audit(db,uid,"team.create",tid); return {"id":str(tid)}
@router.put("/teams/{tid}")
async def update(tid:uuid.UUID,b:Team,r:Request):
    uid,db=await admin(r)
    if not await db.fetchval(f"update teams set {VALUES} where id=$1 returning id",tid,*args(b)): raise HTTPException(404,"Team not found")
    await audit(db,uid,"team.update",tid); return {"updated":True}
@router.post("/teams/{tid}/keys")
async def new_key(tid:uuid.UUID,r:Request):
    uid,db=await admin(r); key="tom_"+secrets.token_urlsafe(32)
    if not await db.fetchval("select 1 from teams where id=$1",tid): raise HTTPException(404,"Team not found")
    await db.execute("insert into api_keys(team_id,key_hash) values($1,$2)",tid,r.app.state.digest(key))
    await audit(db,uid,"key.create",tid); return {"api_key":key}
@router.post("/teams/{tid}/members")
async def member(tid:uuid.UUID,r:Request):
    uid,db=await admin(r); email=str((await r.json()).get("email",""))
    user=await db.fetchval("select id from auth.users where lower(email)=lower($1)",email)
    if not user or not await db.fetchval("select 1 from teams where id=$1",tid): raise HTTPException(404,"User or team not found")
    await db.execute("insert into memberships values($1,$2) on conflict do nothing",user,tid)
    await audit(db,uid,"member.add",tid); return {"added":True}

@router.get("/providers")
async def providers(r:Request):
    await admin(r); import main
    return [{"provider":p,"allowed_models":", ".join(main.models(p)) or "none",
      "circuit":"open" if main.breaker.get(p,(0,0))[1]>__import__("time").time() else "closed"} for p in main.PROVIDERS]
@router.get("/teams/{tid}")
async def detail(tid:uuid.UUID,r:Request):
    _,db=await admin(r)
    async def rows(q): return [dict(x) for x in await db.fetch(q,tid)]
    return {"keys":await rows("select id::text,revoked,created_at from api_keys where team_id=$1 order by created_at desc limit 50"),
      "prompts":await rows("select p.name,v.version,v.version=p.active_version active,v.template from prompts p join prompt_versions v on v.prompt_id=p.id where p.team_id=$1 order by 1,2"),
      "datasets":await rows("select id::text,name from eval_datasets where team_id=$1"),
      "results":await rows("""select e.id::text run,e.status,x.variant,count(x.id) cases,avg(x.correct::int)::float accuracy,avg(x.latency_ms)::int latency_ms,
        sum(x.cost_inr)::float cost_inr from eval_runs e left join eval_results x on x.run_id=e.id where e.team_id=$1 group by e.id,x.variant order by e.created_at desc,3 limit 40"""),
      "cached":await db.fetchval("select count(*) from semantic_cache where team_id=$1 and expires_at>now()",tid)}
@router.delete("/teams/{tid}/keys/{kid}")
async def revoke(tid:uuid.UUID,kid:uuid.UUID,r:Request):
    uid,db=await admin(r)
    await db.execute("update api_keys set revoked=true where id=$1 and team_id=$2",kid,tid)
    await audit(db,uid,"key.revoke",tid); return {"ok":True}
@router.delete("/teams/{tid}/cache")
async def clear(tid:uuid.UUID,r:Request):
    uid,db=await admin(r)
    await db.execute("delete from semantic_cache where team_id=$1",tid)
    await audit(db,uid,"cache.clear",tid); return {"ok":True}
@router.post("/teams/{tid}/prompts/{name}/activate/{version}")
async def activate(tid:uuid.UUID,name:str,version:int,r:Request):
    uid,db=await admin(r)
    if not await db.fetchval("""update prompts p set active_version=$3 where team_id=$1 and name=$2
      and exists(select 1 from prompt_versions v where v.prompt_id=p.id and v.version=$3) returning id""",tid,name,version): raise HTTPException(404,"Version not found")
    await audit(db,uid,"prompt.activate",tid); return {"ok":True}
@router.post("/teams/{tid}/evals/{dataset}/{name}")
async def compare(tid:uuid.UUID,dataset:uuid.UUID,name:str,r:Request):
    """Compare the two newest versions of a prompt on a dataset."""
    uid,db=await admin(r)
    p=await db.fetchrow("select id from prompts where team_id=$1 and name=$2",tid,name)
    v=await db.fetch("select version from prompt_versions where prompt_id=$1 order by version desc limit 2",p["id"]) if p else []
    if len(v)<2 or not await db.fetchval("select 1 from eval_datasets where id=$1 and team_id=$2",dataset,tid): raise HTTPException(400,"Need a dataset and two prompt versions")
    variants=__import__("json").dumps([{"version":x["version"],"model":"auto"} for x in reversed(v)])
    rid=await db.fetchval("insert into eval_runs(team_id,dataset_id,prompt_id,variants) values($1,$2,$3,$4::jsonb) returning id",tid,dataset,p["id"],variants)
    await r.app.state.rd.lpush("evals",str(rid)); await audit(db,uid,"eval.start",tid); return {"ok":True}

async def known(db,tid):
    if not await db.fetchval("select 1 from teams where id=$1",tid): raise HTTPException(404,"Team not found")
@router.post("/teams/{tid}/prompts")
async def add_prompt(tid:uuid.UUID,b:Version,r:Request):
    uid,db=await admin(r); await known(db,tid)
    out=await save_version(db,tid,b); await audit(db,uid,"prompt.save",tid); return out
@router.post("/teams/{tid}/datasets")
async def add_dataset(tid:uuid.UUID,b:Dataset,r:Request):
    uid,db=await admin(r); await known(db,tid)
    out=await save_dataset(db,tid,b); await audit(db,uid,"dataset.create",tid); return out
