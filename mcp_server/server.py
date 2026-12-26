"""MCP server (stdio). Every call goes through the Tomato gateway with one team key."""
import os,httpx
from mcp.server.fastmcp import FastMCP
mcp=FastMCP("tomato-ai")
def client():
    return httpx.AsyncClient(base_url=os.environ.get("TOMATO_URL","http://localhost:8000"),timeout=150,
        headers={"Authorization":"Bearer "+os.environ.get("TOMATO_API_KEY","")})
async def request(method,path,**kw):
    async with client() as c: res=await c.request(method,path,**kw)
    if res.status_code!=200: raise RuntimeError(f"Tomato returned {res.status_code}: {res.text[:300]}")
    return res.json()
@mcp.tool()
async def chat(prompt:str,model:str="auto")->str:
    """Ask a model through Tomato AI."""
    d=await request("POST","/v1/chat/completions",json={"model":model,"messages":[{"role":"user","content":prompt}]})
    return d["choices"][0]["message"]["content"] or ""
@mcp.tool()
async def refund_request(message:str)->dict:
    """Check a refund request with the refund agent (mock orders)."""
    return await request("POST","/v1/agents/refund",json={"message":message})
@mcp.tool()
async def usage(days:int=7)->dict:
    """This team's usage analytics."""
    return await request("GET","/v1/analytics",params={"days":days})
if __name__=="__main__": mcp.run()
