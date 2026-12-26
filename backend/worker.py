import os,json,uuid,asyncio,asyncpg,redis.asyncio as redis
import evals
async def traces(db,rd):
    while True:
        _,raw=await rd.brpop("traces")
        t=json.loads(raw)
        try:
            await db.execute("insert into request_traces(request_id,team_id,provider,model,latency_ms,status,fallback,cache_hit) values($1,$2,$3,$4,$5,$6,$7,$8) on conflict do nothing",
              uuid.UUID(t["request_id"]),uuid.UUID(t["team_id"]),t.get("provider"),t.get("model"),t.get("latency_ms"),t.get("status"),bool(t.get("fallback")),bool(t.get("cache_hit")))
        except Exception as e:
            print("trace failed:",type(e).__name__); await rd.lpush("traces",raw); await asyncio.sleep(5)
async def main():
    db=await asyncpg.create_pool(os.environ["DATABASE_URL"],statement_cache_size=0,min_size=1,max_size=4)
    rd=redis.from_url(os.environ.get("REDIS_URL","redis://redis:6379"),socket_timeout=None)  # brpop must be able to wait
    await asyncio.gather(traces(db,rd),evals.loop(db,rd))
if __name__=="__main__": asyncio.run(main())
