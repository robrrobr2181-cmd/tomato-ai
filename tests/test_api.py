import os,sys,json,asyncio,pathlib
import pytest
if not os.environ.get("TEST_DATABASE_URL"): pytest.skip("set TEST_DATABASE_URL",allow_module_level=True)
os.environ.update(DATABASE_URL=os.environ["TEST_DATABASE_URL"],KEY_HASH_SECRET="t"*32,ENABLE_EVAL_ENDPOINTS="true",
  GEMINI_API_KEY="x",GROQ_API_KEY="x",GEMINI_MODELS="gem-test",GROQ_MODELS="groq-test",REDIS_URL=os.environ.get("REDIS_URL","redis://localhost:6379"))
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/"backend"))
import httpx,main,cache
seen=[]
def upstream(req):
    b=json.loads(req.content); seen.append(b); last=b["messages"][-1]
    if b.get("stream"): return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n')
    msg={"role":"assistant","content":"hello"}
    if b.get("tools") and last["role"]=="user":
        msg={"role":"assistant","content":None,"tool_calls":[{"id":"c1","type":"function","function":{"name":"lookup_order","arguments":'{"order_id":"ORD-1001"}'}}]}
    if b.get("response_format"): msg["content"]='{"a":1}' if "was invalid" in str(last["content"]) else "oops"
    return httpx.Response(200,json={"model":b["model"],"choices":[{"message":msg,"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2,"total_tokens":7}})
async def fake_embed(q): return json.dumps([1.0]+[0.0]*383)
cache.embed=fake_embed
def run(test):
    async def go():
        async with main.life(main.app):
            await main.http.aclose(); main.http=httpx.AsyncClient(transport=httpx.MockTransport(upstream))
            main.breaker.clear(); seen.clear()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url="http://t") as c: await test(c)
            await asyncio.gather(*main.tasks)
    asyncio.run(go())
async def team(c,**body):
    return {"Authorization":"Bearer "+(await c.post("/api/eval/team",json=body)).json()["api_key"]}
async def ask(c,h,text="hello there",headers={},**extra):
    return await c.post("/v1/chat/completions",headers={**h,**headers},json={"model":"auto","messages":[{"role":"user","content":text}],**extra})

def test_contract_and_auth():
    async def t(c):
        assert (await c.get("/api/eval/providers")).json()=={"providers":["gemini","groq"]}
        r=await c.post("/api/eval/team"); assert r.status_code==200 and list(r.json())==["api_key"]
        assert (await ask(c,{"Authorization":"Bearer bad"})).status_code==401
    run(t)
def test_chaos_fallback_and_stream():
    async def t(c):
        h=await team(c)
        for p,other in(("groq","gemini"),("gemini","groq")):
            r=await ask(c,h,"Tell me the time now",headers={"X-Tomato-Chaos":"fail-provider="+p})
            assert r.status_code==200 and r.headers["x-tomato-provider"]==other
        r=await ask(c,h,stream=True); assert r.status_code==200 and "[DONE]" in r.text
    run(t)
def test_limits_and_guardrails():
    async def t(c):
        h=await team(c,rpm=1); assert (await ask(c,h,"my mail is a@b.com")).status_code==200
        assert "a@b.com" not in json.dumps(seen) and (await ask(c,h)).status_code==429
        assert (await ask(c,await team(c,budget_inr=0))).status_code==429
        assert (await ask(c,await team(c,blocked_topics=["casino"]),"casino tips")).status_code==400
    run(t)
def test_cache_is_per_team():
    async def t(c):
        a,b=await team(c),await team(c)
        await ask(c,a,"Explain recursion")
        assert (await ask(c,a,"Explain recursion")).headers.get("x-tomato-cache")=="hit"
        assert "x-tomato-cache" not in (await ask(c,b,"Explain recursion")).headers
        assert (await c.get("/v1/analytics",headers=a)).status_code==200
    run(t)
def test_json_repair():
    async def t(c):
        r=await ask(c,await team(c),response_format={"type":"json_schema","json_schema":{"schema":{"type":"object","required":["a"]}}})
        assert r.status_code==200 and r.headers["x-tomato-repaired"]=="true"
    run(t)
def test_refund_agent():
    async def t(c):
        r=await c.post("/v1/agents/refund",headers=await team(c),json={"message":"Refund ORD-1001"})
        assert r.status_code==200 and r.json()["decision"]=="eligible"
    run(t)
def test_ab_and_shadow(monkeypatch):
    for k,v in dict(AB_MODEL="gem-test",AB_PERCENT="100",SHADOW_MODEL="groq-test",SHADOW_PERCENT="100").items(): monkeypatch.setenv(k,v)
    async def t(c):
        await main.rd.delete("shadow")
        r=await ask(c,await team(c))
        assert r.headers["x-tomato-variant"]=="B" and r.headers["x-tomato-provider"]=="gemini"
        await asyncio.gather(*main.tasks)
        assert json.loads(await main.rd.lindex("shadow",0))["status"]==200
    run(t)
def test_admin_console(monkeypatch):
    import uuid,admin
    uid=uuid.uuid4()
    async def fake_user(r): return uid
    monkeypatch.setattr(admin,"user_id",fake_user)
    async def t(c):
        base="/api/admin/console"
        assert (await c.get(base)).status_code==403
        await main.db.execute("insert into auth.users(id) values($1)",uid)
        await main.db.execute("insert into admins values($1)",uid)
        tid=(await c.post(base+"/teams",json={"name":"qa"})).json()["id"]
        assert (await c.put(f"{base}/teams/{tid}",json={"name":"qa2","rpm":5})).status_code==200
        assert (await c.post(f"{base}/teams/{tid}/keys")).json()["api_key"]
        kid=(await c.get(f"{base}/teams/{tid}")).json()["keys"][0]["id"]
        assert (await c.delete(f"{base}/teams/{tid}/keys/{kid}")).status_code==200
        assert (await c.delete(f"{base}/teams/{tid}/cache")).status_code==200
        assert (await c.post(f"{base}/teams/{tid}/prompts",json={"name":"p","template":"{{question}}"})).json()["version"]==1
        assert (await c.post(f"{base}/teams/{tid}/datasets",json={"name":"d","cases":[{"variables":{"question":"q"},"expected":"a"}]})).status_code==200
        assert len((await c.get(base+"/providers")).json())==2
        assert (await c.get(base)).status_code==200
    run(t)
