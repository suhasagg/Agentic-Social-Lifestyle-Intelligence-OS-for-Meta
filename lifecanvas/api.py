import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST
from .config import tokens, setting
from .store import Store
from .models import Profile, Experience, PlanRequest, Memory, ActionRequest, Capture
from .graph import GRAPH
from .providers import execute, model_draft, Disabled, PendingMedia

REQUESTS=Counter("lifecanvas_requests_total","Authenticated requests")
LIMITS=defaultdict(deque); LOCK=Lock()
bearer=HTTPBearer(auto_error=False)

@asynccontextmanager
async def lifespan(app):
    tokens()
    app.state.store=Store()
    yield

app=FastAPI(title="LifeCanvas Meta",version="0.1.0",lifespan=lifespan)
def db(request: Request): return request.app.state.store
def owner(credentials: HTTPAuthorizationCredentials | None=Depends(bearer)):
    user=None
    if credentials:
        for name,token in tokens().items():
            if secrets.compare_digest(credentials.credentials,token): user=name
    if not user: raise HTTPException(401,"Unauthorized")
    with LOCK:
        q=LIMITS[user]; now=time.monotonic()
        while q and q[0]<now-60: q.popleft()
        if len(q)>=60: raise HTTPException(429,"Rate limited")
        q.append(now)
    REQUESTS.inc()
    return user

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent/"static"/"index.html",headers={"Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'"})
@app.get("/app.js")
def script(): return FileResponse(Path(__file__).parent/"static"/"app.js",media_type="text/javascript")
@app.get("/app.css")
def css(): return FileResponse(Path(__file__).parent/"static"/"app.css",media_type="text/css")
@app.get("/health")
def health(): return {"status":"ok"}
@app.get("/ready")
def ready(store=Depends(db)):
    with store.connect() as connection: connection.execute("SELECT 1")
    return {"status":"ready"}
@app.get("/metrics")
def metrics(user=Depends(owner)): return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
@app.put("/v1/profile")
def profile(p:Profile,user=Depends(owner),store=Depends(db)):
    store.put(user,"profile","self",p.model_dump(mode="json"));return p
@app.put("/v1/consent/{other}")
def grant(other:str,user=Depends(owner),store=Depends(db)):
    if other not in tokens() or other==user: raise HTTPException(400,"Unknown participant")
    store.put(user,"consent",other,{"peer":other});return {"granted":True}
@app.delete("/v1/consent/{other}")
def revoke(other:str,user=Depends(owner),store=Depends(db)):
    store.delete(user,"consent",other);return {"revoked":True}
@app.put("/v1/catalog")
def catalog(e:Experience,user=Depends(owner),store=Depends(db)):
    store.put(user,"catalog",e.id,e.model_dump(mode="json"));return e
@app.get("/v1/catalog")
def catalog_list(user=Depends(owner),store=Depends(db)): return store.list(user,"catalog")
@app.post("/v1/memory")
def memory(m:Memory,user=Depends(owner),store=Depends(db)):
    key=str(uuid.uuid4());store.put(user,"memory",key,{"id":key,**m.model_dump(mode="json")});return {"id":key}
@app.get("/v1/memory")
def memories(user=Depends(owner),store=Depends(db)): return store.list(user,"memory")
@app.delete("/v1/memory/{key}")
def delete_memory(key:str,user=Depends(owner),store=Depends(db)):
    store.delete(user,"memory",key);return {"deleted":True}
@app.post("/v1/capture")
def capture(c:Capture,user=Depends(owner),store=Depends(db)):
    if not c.consent: raise HTTPException(403,"Capture consent required")
    key=str(uuid.uuid4());store.put(user,"memory",key,{"id":key,"title":"Wearable context","note":c.context});return {"id":key}
@app.post("/v1/plans")
def plan(q:PlanRequest,user=Depends(owner),store=Depends(db)):
    profiles=[store.get(user,"profile","self") or {}]
    for other in set(q.members)-{user}:
        p=store.get(other,"profile","self")
        if not p or not p.get("sharing") or not store.get(other,"consent",user) or not store.get(user,"consent",other):
            raise HTTPException(403,"Participant consent missing")
        profiles.append({"interests":p.get("interests",[])})
    result=GRAPH.invoke({"request":q.model_dump(mode="json"),"profiles":profiles,
        "catalog":store.list(user,"catalog"),"memories":store.list(user,"memory"),"prior":[],"candidates":[],"insights":[]})
    key=str(uuid.uuid4())
    # Do not retain or return other participants' interests/graph paths; retain aggregate plan only.
    public={k:result[k] for k in ("itinerary","score","evaluation","creator","recovery")}
    public["agents"]=[i["agent"] for i in result["insights"]]
    public["id"]=key;store.put(user,"plan",key,public);store.audit(user,"plan_created",key);return public
@app.get("/v1/plans/{key}")
def get_plan(key:str,user=Depends(owner),store=Depends(db)):
    p=store.get(user,"plan",key)
    if not p: raise HTTPException(404,"Plan not found")
    return p
@app.post("/v1/actions")
def propose(a:ActionRequest,user=Depends(owner),store=Depends(db)):
    body=a.model_dump(mode="json")
    if a.kind=="booking":
        e=store.get(user,"catalog",a.experience_id or "")
        if not e or not e["bookable"]: raise HTTPException(400,"Not a bookable catalog item")
        body["source"]=e["source"]
    if a.kind=="instagram_reel" and (not a.media_url or a.media_url.scheme!="https"): raise HTTPException(400,"HTTPS video URL required")
    if a.kind in ("facebook_post","messenger_reply") and not a.text: raise HTTPException(400,"Text required")
    if a.kind in ("whatsapp_template","messenger_reply"):
        if not a.recipient or not a.recipient.isascii() or not a.recipient.isdigit(): raise HTTPException(400,"Valid recipient required")
        # Explicit allowlist of opted-in recipients, provisioned by deployment operator.
        if a.recipient not in setting("META_ALLOWED_RECIPIENTS").split(","): raise HTTPException(403,"Recipient not authorized")
    if a.kind=="whatsapp_template" and not a.template: raise HTTPException(400,"Approved template required")
    key=store.propose(user,body);return store.action(user,key)
@app.get("/v1/actions/{key}")
def action_status(key:str,user=Depends(owner),store=Depends(db)):
    a=store.action(user,key)
    if not a: raise HTTPException(404,"Action not found")
    return a
@app.post("/v1/actions/{key}/reject")
def reject(key:str,user=Depends(owner),store=Depends(db)):
    if not store.transition(user,key,"pending","rejected"): raise HTTPException(409,"Not pending")
    return store.action(user,key)
@app.post("/v1/actions/{key}/approve")
async def approve(key:str,user=Depends(owner),store=Depends(db)):
    a=store.action(user,key)
    if not a: raise HTTPException(404,"Action not found")
    # Shared provider credentials are deliberately bound to one operator identity.
    if user!=setting("LC_EXECUTOR_USER"): raise HTTPException(403,"External execution not authorized")
    if not store.transition(user,key,"pending","executing"): raise HTTPException(409,"Already claimed or terminal")
    try:
        result=await execute(a["body"],key)
    except (Disabled,ValueError):
        store.transition(user,key,"executing","blocked",{"reason":"Configuration or validation failure"})
    except PendingMedia:
        store.transition(user,key,"executing","pending",{"reason":"Media not ready; approve again later"})
    except Exception:
        # A timeout may mean provider accepted the mutation. Never automatically replay.
        store.transition(user,key,"executing","unknown",{"reason":"Provider outcome uncertain; reconcile manually"})
    else:
        store.transition(user,key,"executing","completed",result)
    return store.action(user,key)
@app.post("/v1/actions/{key}/prepare-publish")
def publish(key:str,user=Depends(owner),store=Depends(db)):
    a=store.action(user,key)
    if not a or a["state"]!="completed" or a["body"]["kind"]!="instagram_reel": raise HTTPException(409,"No uploaded container")
    # Atomically consume original container before making a new publish intent.
    if not store.transition(user,key,"completed","publish_prepared",a["result"]): raise HTTPException(409,"Already prepared")
    new=store.propose(user,{"kind":"instagram_publish","container_id":a["result"]["container_id"]})
    return store.action(user,new)
@app.post("/v1/creator/{key}")
async def creative(key:str,user=Depends(owner),store=Depends(db)):
    p=store.get(user,"plan",key)
    if not p: raise HTTPException(404,"Plan not found")
    try: draft=await model_draft(p["creator"]["caption"])
    except Disabled: raise HTTPException(503,"Model not configured")
    except Exception: raise HTTPException(502,"Model unavailable")
    return {"draft":draft,"published":False}
@app.get("/webhooks/meta")
def verify(request:Request):
    p=request.query_params; token=setting("META_VERIFY_TOKEN")
    if token and p.get("hub.mode")=="subscribe" and secrets.compare_digest(p.get("hub.verify_token",""),token):
        return PlainTextResponse(p.get("hub.challenge",""))
    raise HTTPException(403,"Verification failed")
@app.post("/webhooks/meta")
async def webhook(request:Request,store=Depends(db)):
    secret=setting("META_APP_SECRET")
    if not secret: raise HTTPException(503,"Webhook disabled")
    body=bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body)>1024*1024: raise HTTPException(413,"Payload too large")
    expected="sha256="+hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,request.headers.get("X-Hub-Signature-256","")): raise HTTPException(403,"Invalid signature")
    return {"accepted":True,"new":store.receipt(hashlib.sha256(body).hexdigest())}
@app.delete("/v1/me")
def erase(user=Depends(owner),store=Depends(db)):
    store.erase(user);return {"deleted_local_data":True,"external_data_deleted":False}
