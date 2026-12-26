"""Runs the real worker process (idle first) and a full evaluation through the gateway."""
import sys,subprocess,asyncio,os
import pytest
if not os.environ.get("TEST_DATABASE_URL"): pytest.skip("set TEST_DATABASE_URL",allow_module_level=True)
from test_api import run,team,ask,main,httpx
import evals
def test_worker_traces_after_idle():
    async def t(c):
        await main.rd.delete("traces","evals")
        p=subprocess.Popen([sys.executable,"worker.py"],cwd=os.path.dirname(evals.__file__))
        try:
            await asyncio.sleep(12)  # longer than client default timeouts
            assert p.poll() is None, "worker exited while idle"
            rid=(await ask(c,await team(c))).headers["x-request-id"]
            for _ in range(30):
                await asyncio.sleep(.2)
                if await main.db.fetchval("select 1 from request_traces where request_id=$1::uuid",rid): break
            else: raise AssertionError("trace not stored")
        finally: p.terminate()
    run(t)
def test_evaluation(monkeypatch):
    real=httpx.AsyncClient
    async def t(c):
        h=await team(c)
        for tpl in("Say {{w}}","Please say {{w}}"): assert (await c.post("/v1/prompts",headers=h,json={"name":"p","template":tpl})).status_code==200
        d=(await c.post("/v1/evals/datasets",headers=h,json={"name":"d","cases":[{"variables":{"w":"hello"},"expected":"hello"}]})).json()["dataset_id"]
        rid=(await c.post("/v1/evals/runs",headers=h,json={"dataset_id":d,"prompt":"p","variants":[{"version":1},{"version":2}]})).json()["run_id"]
        monkeypatch.setattr(evals.httpx,"AsyncClient",lambda **kw:real(transport=httpx.ASGITransport(app=main.app),base_url="http://t"))
        await evals.execute(main.db,__import__("uuid").UUID(rid))
        monkeypatch.setattr(evals.httpx,"AsyncClient",real)
        out=(await c.get("/v1/evals/runs/"+rid,headers=h)).json()
        assert out["status"]=="done" and [x["accuracy"] for x in out["summary"]]==[1.0,1.0],out
    run(t)
