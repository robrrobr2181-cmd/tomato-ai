import sys,pathlib,asyncio
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/"backend"))
from agent import run_agent
def test_code_decides_not_model():
    replies=[{"role":"assistant","tool_calls":[{"id":"c1","function":{"name":"lookup_order","arguments":'{"order_id":"ord-1002"}'}}]},
             {"role":"assistant","content":"Sure, eligible!"}]
    async def llm(msgs,tools): return replies.pop(0)
    async def lookup(oid): return {"order_id":oid,"status":"delivered","refunded":False,"delivered_days":30}
    out=asyncio.run(run_agent("refund ORD-1002",llm,lookup))
    assert out["decision"]=="ineligible" and out["tool_history"][0]["tool"]=="lookup_order"
