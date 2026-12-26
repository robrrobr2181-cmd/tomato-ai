import os,secrets,uuid
from fastapi import APIRouter,Request,HTTPException
from analytics import report
router=APIRouter(prefix="/api/me")
async def user_id(r):
    async with __import__("httpx").AsyncClient(timeout=10) as h:
        res=await h.get(os.environ["SUPABASE_URL"]+"/auth/v1/user",headers={"apikey":os.environ["SUPABASE_ANON_KEY"],"Authorization":r.headers.get("authorization","")})
    if res.status_code!=200: raise HTTPException(401,"Please sign in again")
    return uuid.UUID(res.json()["id"])
async def team(r):
    row=await r.app.state.db.fetchrow("""select t.id,t.name,t.rpm,t.budget_inr::float budget_inr,t.used_inr::float used_inr,t.token_budget,t.used_tokens
      from memberships m join teams t on t.id=m.team_id where m.user_id=$1 order by t.created_at limit 1""",await user_id(r))
    if not row: raise HTTPException(403,"Your account is not in a team")
    return dict(row)
@router.get("")
async def overview(r:Request):
    t=await team(r); db=r.app.state.db
    keys=await db.fetch("select id::text,revoked,created_at from api_keys where team_id=$1 order by created_at desc limit 20",t["id"])
    stats=await report(db,t["id"],7)
    t["id"]=str(t["id"])
    return {"team":t,"keys":[dict(k) for k in keys],"cache":{x:int(await r.app.state.rd.get(f"cache:{t['id']}:{x}") or 0) for x in("hit","miss")},**stats}
@router.post("/keys")
async def create(r:Request):
    t=await team(r); key="tom_"+secrets.token_urlsafe(32)
    await r.app.state.db.execute("insert into api_keys(team_id,key_hash) values($1,$2)",t["id"],r.app.state.digest(key))
    return {"api_key":key}
@router.delete("/keys/{key_id}")
async def revoke(key_id:uuid.UUID,r:Request):
    t=await team(r)
    await r.app.state.db.execute("update api_keys set revoked=true where id=$1 and team_id=$2",key_id,t["id"])
    return {"revoked":True}
