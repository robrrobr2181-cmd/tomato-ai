import json,uuid
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field
from checks import fill
router=APIRouter(prefix="/v1")
class Version(BaseModel): name:str=Field(min_length=1,max_length=100); template:str=Field(min_length=1,max_length=20000)
class Case(BaseModel): variables:dict[str,str]; expected:str=Field(min_length=1)
class Dataset(BaseModel): name:str; cases:list[Case]=Field(min_length=1,max_length=50)
class Variant(BaseModel): version:int; model:str="auto"
class Run(BaseModel): dataset_id:uuid.UUID; prompt:str; variants:list[Variant]=Field(min_length=2,max_length=4)

async def ctx(r): return await r.app.state.team_of(r), r.app.state.db
async def find(db,team,name):
    p=await db.fetchrow("select * from prompts where team_id=$1 and name=$2",team,name)
    if not p: raise HTTPException(404,"Prompt not found")
    return p
async def render(db,team,spec):
    p=await find(db,team,spec["name"])
    t=await db.fetchval("select template from prompt_versions where prompt_id=$1 and version=$2",p["id"],int(spec.get("version") or p["active_version"]))
    if t is None: raise HTTPException(404,"Version not found")
    try: return [{"role":"user","content":fill(t,spec.get("variables",{}))}]
    except KeyError as e: raise HTTPException(400,f"Missing variable {e}")

@router.post("/prompts")
async def add_version(b:Version,r:Request):
    team,db=await ctx(r); return await save_version(db,team,b)
async def save_version(db,team,b):
    async with db.acquire() as c, c.transaction():
        pid=await c.fetchval("insert into prompts(team_id,name) values($1,$2) on conflict(team_id,name) do update set name=excluded.name returning id",team,b.name)
        v=await c.fetchval("insert into prompt_versions select $1,coalesce(max(version),0)+1,$2 from prompt_versions where prompt_id=$1 returning version",pid,b.template)
    return {"name":b.name,"version":v}
@router.get("/prompts/{name}")
async def versions(name:str,r:Request):
    team,db=await ctx(r); p=await find(db,team,name)
    rows=await db.fetch("select version,template from prompt_versions where prompt_id=$1 order by version",p["id"])
    return {"active_version":p["active_version"],"versions":[dict(x) for x in rows]}
@router.post("/prompts/{name}/activate/{version}")
async def activate(name:str,version:int,r:Request):
    team,db=await ctx(r); p=await find(db,team,name)
    if not await db.fetchval("select 1 from prompt_versions where prompt_id=$1 and version=$2",p["id"],version): raise HTTPException(404,"Version not found")
    await db.execute("update prompts set active_version=$2 where id=$1",p["id"],version)
    return {"active_version":version}
@router.post("/evals/datasets")
async def dataset(b:Dataset,r:Request):
    team,db=await ctx(r); return await save_dataset(db,team,b)
async def save_dataset(db,team,b):
    async with db.acquire() as c, c.transaction():
        did=await c.fetchval("insert into eval_datasets(team_id,name) values($1,$2) returning id",team,b.name)
        await c.executemany("insert into eval_cases(dataset_id,variables,expected) values($1,$2::jsonb,$3)",[(did,json.dumps(x.variables),x.expected) for x in b.cases])
    return {"dataset_id":did}
@router.post("/evals/runs")
async def run(b:Run,r:Request):
    team,db=await ctx(r); p=await find(db,team,b.prompt)
    if not await db.fetchval("select 1 from eval_datasets where id=$1 and team_id=$2",b.dataset_id,team): raise HTTPException(404,"Dataset not found")
    rid=await db.fetchval("insert into eval_runs(team_id,dataset_id,prompt_id,variants) values($1,$2,$3,$4::jsonb) returning id",
        team,b.dataset_id,p["id"],json.dumps([v.model_dump() for v in b.variants]))
    await r.app.state.rd.lpush("evals",str(rid))
    return {"run_id":rid,"status":"queued"}
@router.get("/evals/runs/{run_id}")
async def results(run_id:uuid.UUID,r:Request):
    team,db=await ctx(r)
    run=await db.fetchrow("select status,variants from eval_runs where id=$1 and team_id=$2",run_id,team)
    if not run: raise HTTPException(404,"Run not found")
    rows=await db.fetch("""select variant,count(*) cases,avg(correct::int)::float accuracy,avg(latency_ms)::float latency_ms,
      sum(cost_inr)::float cost_inr,count(error) errors from eval_results where run_id=$1 group by variant order by variant""",run_id)
    return {"status":run["status"],"variants":json.loads(run["variants"]),"summary":[dict(x) for x in rows]}
