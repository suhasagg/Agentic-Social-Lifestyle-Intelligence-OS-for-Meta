"""Local stdio MCP: deploy only as a trusted user's process, never as public unauthenticated server."""
import os
import httpx
from mcp.server.fastmcp import FastMCP

mcp=FastMCP("LifeCanvas Lifestyle")
def call(method,path,body=None):
    token=os.environ["LC_MCP_TOKEN"]
    response=httpx.request(method,os.getenv("LC_API_URL","http://127.0.0.1:8000")+path,
        headers={"Authorization":"Bearer "+token},json=body,timeout=30)
    response.raise_for_status()
    return response.json()

@mcp.tool()
def plan_experience(intent:str,city:str,starts:str,ends:str,budget_minor:int,currency:str="INR"):
    """Propose a catalog-grounded plan. Does not make bookings."""
    return call("POST","/v1/plans",{"intent":intent,"city":city,"starts":starts,"ends":ends,"budget_minor":budget_minor,"currency":currency})

@mcp.tool()
def get_plan(plan_id:str):
    """Read the calling user's plan."""
    return call("GET","/v1/plans/"+plan_id)

@mcp.tool()
def request_booking(experience_id:str):
    """Create a pending booking intent. Human approval in LifeCanvas is required."""
    return call("POST","/v1/actions",{"kind":"booking","experience_id":experience_id})

if __name__=="__main__": mcp.run(transport="stdio")
