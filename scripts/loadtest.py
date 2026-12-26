"""50 concurrent streams through the gateway vs. direct to a fake provider.
Needs a THROWAWAY database (TEST_DATABASE_URL) with the schema, plus Redis. It creates teams."""
import os,sys,json,time,asyncio,pathlib,subprocess,statistics
import httpx,uvicorn
ROOT=pathlib.Path(__file__).parents[1]
CHUNK='data: {"choices":[{"delta":{"content":"x"}}]}\n\n'
async def provider(scope,receive,send):
    if scope["type"]!="http": return
    while (await receive()).get("more_body"): pass
    await send({"type":"http.response.start","status":200,"headers":[(b"content-type",b"text/event-stream")]})
    await asyncio.sleep(.2)
    for _ in range(10):
        await send({"type":"http.response.body","body":CHUNK.encode(),"more_body":True}); await asyncio.sleep(.05)
    await send({"type":"http.response.body","body":b'data: {"choices":[],"usage":{"prompt_tokens":5,"completion_tokens":10}}\n\ndata: [DONE]\n\n'})
async def measure(c,url,heads,total=int(os.environ.get("TOTAL",500)),conc=int(os.environ.get("CONC",50))):
    sem=asyncio.Semaphore(conc); first=[]; full=[]; errors=0
    async def one(i):
        nonlocal errors
        async with sem:
            t=time.perf_counter()
            try:
                async with c.stream("POST",url,headers=heads[i%len(heads)],json={"model":"auto","stream":True,"messages":[{"role":"user","content":"hi"}]}) as r:
                    got=None
                    async for _ in r.aiter_bytes(): got=got or time.perf_counter()
                    if r.status_code!=200: errors+=1; return
                first.append((got-t)*1000); full.append((time.perf_counter()-t)*1000)
            except httpx.HTTPError: errors+=1
    await asyncio.gather(*(one(i) for i in range(total)))
    p=lambda v,q: round(statistics.quantiles(v,n=100)[q-1],1)
    return {"ok":len(full),"errors":errors,"first_p50":p(first,50),"first_p95":p(first,95),"total_p95":p(full,95)}
async def client():
    async with httpx.AsyncClient(timeout=60,limits=httpx.Limits(max_connections=100)) as c:
        heads=[]
        for _ in range(40):
            key=(await c.post("http://127.0.0.1:9000/api/eval/team",json={"rpm":100000,"budget_inr":100000})).json()["api_key"]
            heads.append({"Authorization":"Bearer "+key})
        direct=await measure(c,"http://127.0.0.1:9100/",heads)
        gw=await measure(c,"http://127.0.0.1:9000/v1/chat/completions",heads)
    print("direct ",direct); print("gateway",gw)
    print("added p95 ms: first byte",round(gw["first_p95"]-direct["first_p95"],1),"| full response",round(gw["total_p95"]-direct["total_p95"],1))
def serve(mode):
    if mode=="provider": uvicorn.run(provider,port=9100,log_level="error",lifespan="off"); return
    sys.path.insert(0,str(ROOT/"backend")); import main
    main.PROVIDERS={p:("http://127.0.0.1:9100/",pre) for p,(_,pre) in main.PROVIDERS.items()}
    uvicorn.run(main.app,port=9000,log_level="error")
if __name__=="__main__":
    if len(sys.argv)>1: serve(sys.argv[1]); sys.exit()
    env={**os.environ,"DATABASE_URL":os.environ["TEST_DATABASE_URL"],"KEY_HASH_SECRET":"t"*32,"ENABLE_EVAL_ENDPOINTS":"true",
         "GEMINI_API_KEY":"x","GROQ_API_KEY":"x","GEMINI_MODELS":"g","GROQ_MODELS":"q","REDIS_URL":os.environ.get("REDIS_URL","redis://localhost:6379")}
    procs=[subprocess.Popen([sys.executable,__file__,m],env=env) for m in("provider","gateway")]
    try: time.sleep(4); asyncio.run(client())
    finally:
        for p in procs: p.terminate()
