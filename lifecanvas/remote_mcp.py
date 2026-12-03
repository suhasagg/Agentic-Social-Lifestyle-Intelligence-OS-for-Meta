"""Stateless HTTP MCP bridge for approved connector onboarding.
Separate per-owner connector tokens, no booking/approval or private memory tools.
Run as a standalone ASGI app behind TLS; no consumer-Muse registration is implied.
"""
import contextvars,json,secrets,os
import httpx
from mcp.server.fastmcp import FastMCP
from starlette.responses import PlainTextResponse
from .config import tokens
caller=contextvars.ContextVar("connector_caller",default=None)
mcp=FastMCP("LifeCanvas Social Lifestyle",stateless_http=True,json_response=True,host="127.0.0.1")
def call(method,path,body=None):
    user=caller.get()
    if not user: raise PermissionError("Missing connector identity")
    with httpx.Client(timeout=30,follow_redirects=False) as client:
        r=client.request(method,os.getenv("LC_API_URL","http://127.0.0.1:8000").rstrip("/")+path,
            headers={"Authorization":"Bearer "+tokens()[user]},json=body)
        if r.status_code>=400: raise ValueError("LifeCanvas request failed")
        return r.json()
@mcp.tool()
def plan_experience(intent:str,city:str,starts:str,ends:str,budget_minor:int,currency:str="INR"):
    """Propose an itinerary from the user's catalog without recalling private memory or making bookings."""
    return call("POST","/v1/plans",{"intent":intent,"city":city,"starts":starts,"ends":ends,"budget_minor":budget_minor,"currency":currency,"memory_enabled":False,"model_routing":False})
@mcp.tool()
def list_catalog():
    """List the connected user's catalog of experiences. Does not confirm availability."""
    return call("GET","/v1/catalog")
class ConnectorAuth:
    def __init__(self,app): self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            await self.app(scope,receive,send);return
        try:
            configured=json.loads(os.getenv("LC_CONNECTOR_TOKENS","{}"))
            api_tokens=tokens()
            if not isinstance(configured,dict) or any(u not in api_tokens or not isinstance(t,str) or len(t)<32 or t in api_tokens.values() for u,t in configured.items()) or len(set(configured.values()))!=len(configured): raise ValueError()
            header=dict(scope.get("headers",[])).get(b"authorization",b"").decode("ascii")
            user=next((u for u,t in configured.items() if secrets.compare_digest(header,"Bearer "+t)),None)
        except Exception: user=None
        if not user:
            await PlainTextResponse("Unauthorized",status_code=401,headers={"WWW-Authenticate":"Bearer"})(scope,receive,send);return
        ctx=caller.set(user)
        try: await self.app(scope,receive,send)
        finally: caller.reset(ctx)
app=ConnectorAuth(mcp.streamable_http_app())
