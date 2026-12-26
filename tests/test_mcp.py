import sys,pathlib,asyncio
import pytest,httpx
pytest.importorskip("mcp")
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/"mcp_server"))
import server
def test_tools(monkeypatch):
    def gateway(req):
        assert req.headers["authorization"]=="Bearer k" and req.url.path=="/v1/chat/completions"
        return httpx.Response(200,json={"choices":[{"message":{"content":"hello"}}]})
    monkeypatch.setattr(server,"client",lambda:httpx.AsyncClient(transport=httpx.MockTransport(gateway),base_url="http://t",headers={"Authorization":"Bearer k"}))
    async def go():
        assert {t.name for t in await server.mcp.list_tools()}=={"chat","refund_request","usage"}
        assert "hello" in str(await server.mcp.call_tool("chat",{"prompt":"hi"}))
    asyncio.run(go())
