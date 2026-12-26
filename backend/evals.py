import os,json,time,uuid,hmac,hashlib,secrets,asyncio,httpx
async def one(http,key,body):
    for _ in range(5):
        start=time.time()
        res=await http.post("/v1/chat/completions",json=body,headers={"Authorization":"Bearer "+key,"x-tomato-no-cache":"1"})
        if res.status_code==429 and "Rate limit" in res.text: await asyncio.sleep(61-time.time()%60); continue
        res.raise_for_status()
        return res.json(),int((time.time()-start)*1000)
    raise RuntimeError("rate limited")
async def execute(db,run_id):
    run=await db.fetchrow("update eval_runs set status='running' where id=$1 and status='queued' returning *",run_id)
    if not run: return
    name=await db.fetchval("select name from prompts where id=$1",run["prompt_id"])
    cases=await db.fetch("select * from eval_cases where dataset_id=$1",run["dataset_id"])
    # temporary team key so every call goes through the gateway; revoked afterwards
    key="tom_"+secrets.token_urlsafe(32)
    kid=await db.fetchval("insert into api_keys(team_id,key_hash) values($1,$2) returning id",run["team_id"],
        hmac.new(os.environ["KEY_HASH_SECRET"].encode(),key.encode(),hashlib.sha256).hexdigest())
    status="failed"
    try:
        async with httpx.AsyncClient(base_url=os.environ.get("GATEWAY_URL","http://api:8000"),timeout=150) as http:
            for case in cases:
                for i,v in enumerate(json.loads(run["variants"])):
                    model=latency=cost=err=None; ok=False
                    try:
                        data,latency=await one(http,key,{"model":v["model"],"temperature":0,
                            "prompt":{"name":name,"version":v["version"],"variables":json.loads(case["variables"])}})
                        model=data.get("model"); ok=case["expected"].lower() in (data["choices"][0]["message"].get("content") or "").lower()
                        cost=data.get("usage",{}).get("total_tokens",0)/1000*float(os.environ.get("INR_PER_1K","0.05"))
                    except Exception as e: err=type(e).__name__
                    await db.execute("insert into eval_results(run_id,case_id,variant,model,correct,latency_ms,cost_inr,error) values($1,$2,$3,$4,$5,$6,$7::float8::numeric,$8)",
                        run_id,case["id"],i,model,ok,latency,cost,err)
        status="done"
    finally:
        await db.execute("update api_keys set revoked=true where id=$1",kid)
        await db.execute("update eval_runs set status=$2 where id=$1",run_id,status)
async def loop(db,rd):
    while True:
        _,raw=await rd.brpop("evals")
        try: await execute(db,uuid.UUID(raw.decode()))
        except Exception as e: print("eval failed:",type(e).__name__)
