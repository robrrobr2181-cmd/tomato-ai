import os,hmac,json
from fastapi import APIRouter,Request,HTTPException
router=APIRouter()
# $1 = team id (null means all teams), $2 = days
W="($1::uuid is null or team_id=$1) and created_at>now()-make_interval(days=>$2)"
SUMMARY=f"""select count(*) total_requests,
 percentile_cont(.5) within group(order by latency_ms) filter(where not cache_hit) p50_ms,
 percentile_cont(.95) within group(order by latency_ms) filter(where not cache_hit) p95_ms,
 coalesce(avg((status>=400)::int),0)::float error_rate,
 coalesce(avg(cache_hit::int),0)::float cache_hit_share,
 coalesce(avg(fallback::int),0)::float fallback_rate from request_traces where {W}"""
PROVIDERS=f"""select provider,model,count(*) calls,coalesce(sum(input_tokens),0)::bigint input_tokens,
 coalesce(sum(output_tokens),0)::bigint output_tokens,coalesce(sum(cost_inr),0)::float cost_inr
 from usage_ledger where {W} group by 1,2 order by 3 desc"""
TEAMS=f"""select team_id::text,sum(cost_inr)::float cost_inr,sum(coalesce(input_tokens,0)+coalesce(output_tokens,0))::bigint tokens
 from usage_ledger where {W} group by 1 order by 2 desc"""
RECENT=f"""select request_id::text,provider,model,status,latency_ms,cache_hit,fallback,created_at from request_traces
 where {W} order by created_at desc limit 50"""
async def report(db,team,days):
    days=max(1,min(days,90))
    return {"days":days,"summary":dict(await db.fetchrow(SUMMARY,team,days)),
      "providers":[dict(x) for x in await db.fetch(PROVIDERS,team,days)],
      "recent":[dict(x) for x in await db.fetch(RECENT,team,days)]}
@router.get("/v1/analytics")
async def mine(r:Request,days:int=7):
    return await report(r.app.state.db,await r.app.state.team_of(r),days)
@router.get("/api/admin/analytics")
async def everyone(r:Request,days:int=7):
    t=os.environ.get("ADMIN_TOKEN","")
    if len(t)<32 or not hmac.compare_digest(r.headers.get("x-admin-token","").encode(),t.encode()): raise HTTPException(403,"Admin token required")
    db=r.app.state.db; out=await report(db,None,days)
    out["teams"]=[dict(x) for x in await db.fetch(TEAMS,None,out["days"])]
    out["shadow"]=[json.loads(x) for x in await r.app.state.rd.lrange("shadow",0,49)]
    return out
