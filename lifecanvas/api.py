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
from .memory import enrich, public as memory_public, retrieve, consolidate
from .runtime import execute_run, RunFailed, purge_checkpoints
from .negotiation import Ballot, create as create_group, get as get_group, visible, vote, reconcile
from pydantic import BaseModel, Field
from typing import Literal
import httpx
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
    if setting("LC_REDIS_URL"):
        import redis
        key="lc:limit:"+hashlib.sha256(user.encode()).hexdigest()+":"+str(int(time.time())//60)
        try:
            with redis.Redis.from_url(setting("LC_REDIS_URL"),socket_timeout=2,socket_connect_timeout=2) as client:
                count=client.eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],120) end; return n",1,key)
        except Exception: raise HTTPException(503,"Rate limiter unavailable")
        if count>60: raise HTTPException(429,"Rate limited")
    else:
        with LOCK:
            q=LIMITS[user]; current=time.monotonic()
            while q and q[0]<current-60: q.popleft()
            if len(q)>=60: raise HTTPException(429,"Rate limited")
            q.append(current)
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
    key=str(uuid.uuid4())
    if m.happened_at and m.happened_at.utcoffset() is None: raise HTTPException(422,"Timezone required")
    try: record=enrich({"id":key,**m.model_dump(mode="json")})
    except Exception: raise HTTPException(502,"Embedding provider unavailable")
    store.put(user,"memory",key,record);store.delete(user,"memory_summary","consolidated")
    return {"id":key}
@app.get("/v1/memory")
def memories(user=Depends(owner),store=Depends(db)): return [memory_public(m) for m in store.list(user,"memory")]
@app.delete("/v1/memory/{key}")
def delete_memory(key:str,user=Depends(owner),store=Depends(db)):
    try: purge_checkpoints(store,user)
    except ValueError: raise HTTPException(409,"Active run; retry after completion")
    from .knowledge import erase
    erase(user)
    store.delete(user,"memory",key);store.delete(user,"memory_summary","consolidated");return {"deleted":True}
@app.post("/v1/capture")
def capture(c:Capture,user=Depends(owner),store=Depends(db)):
    if not c.consent: raise HTTPException(403,"Capture consent required")
    key=str(uuid.uuid4());store.put(user,"memory",key,enrich({"id":key,"title":"Wearable context","note":c.context,"category":"multimodal","tags":[]}));return {"id":key}
@app.post("/v1/plans")
def plan(q:PlanRequest,user=Depends(owner),store=Depends(db)):
    profiles=[store.get(user,"profile","self") or {}]
    for other in set(q.members)-{user}:
        p=store.get(other,"profile","self")
        if not p or not p.get("sharing") or not store.get(other,"consent",user) or not store.get(user,"consent",other):
            raise HTTPException(403,"Participant consent missing")
        profiles.append({"interests":p.get("interests",[])})
    try: return execute_run(store,user,q.model_dump(mode="json"),profiles)
    except RunFailed as exc: raise HTTPException(503,{"reason":"Workflow failed","run_id":exc.key})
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
    except Disabled:
        store.transition(user,key,"executing","blocked",{"reason":"Provider configuration missing"})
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
    try: purge_checkpoints(store,user)
    except ValueError: raise HTTPException(409,"Active run")
    from .media import erase_media
    from .knowledge import erase
    erase(user)
    erase_media(user)
    store.erase(user);return {"deleted_local_data":True,"external_data_deleted":False}

class SearchMemory(BaseModel):
    query:str=Field(min_length=1,max_length=2000)
    limit:int=Field(default=8,ge=1,le=30)
    category:Literal["episodic","semantic","procedural","multimodal"]|None=None
    external:bool=False
@app.post("/v1/memory/search")
def search_memory(q:SearchMemory,user=Depends(owner),store=Depends(db)):
    try: return retrieve(store.memory_candidates(user,q.query),q.query,q.limit,q.external,q.category)
    except Exception: raise HTTPException(502,"Retrieval provider unavailable")
@app.post("/v1/memory/consolidate")
def consolidate_memory(user=Depends(owner),store=Depends(db)): return consolidate(store,user)
class Feedback(BaseModel):
    experience_id:str=Field(min_length=1,max_length=80)
    rating:Literal[-1,1]
@app.post("/v1/feedback")
def feedback(f:Feedback,user=Depends(owner),store=Depends(db)):
    e=store.get(user,"catalog",f.experience_id)
    if not e: raise HTTPException(404,"Experience not found")
    store.put(user,"feedback",e["id"],{"id":e["id"],"tags":e["tags"],"rating":f.rating})
    store.delete(user,"memory_summary","consolidated")
    return {"saved":True}
@app.get("/v1/sessions/{key}")
def session(key:str,user=Depends(owner),store=Depends(db)):
    s=store.get(user,"session",key)
    if not s: raise HTTPException(404,"Session not found")
    return s
@app.get("/v1/runs/{key}")
def run_status(key:str,user=Depends(owner),store=Depends(db)):
    r=store.get(user,"run",key)
    if not r: raise HTTPException(404,"Run not found")
    return {"id":key,"status":r["status"],"checkpointed":r["checkpointed"]}
@app.post("/v1/runs/{key}/resume")
def resume(key:str,user=Depends(owner),store=Depends(db)):
    r=store.get(user,"run",key)
    if not r: raise HTTPException(404,"Run not found")
    if not r["checkpointed"] or r["status"]!="failed": raise HTTPException(409,"Only failed solo runs can resume")
    try: return execute_run(store,user,r["request"],[store.get(user,"profile","self") or {}],key)
    except ValueError: raise HTTPException(409,"Run already claimed")
    except RunFailed: raise HTTPException(503,{"run_id":key,"reason":"Resume failed"})
@app.post("/v1/groups")
def group(q:PlanRequest,user=Depends(owner),store=Depends(db)):
    try: return create_group(store,user,q)
    except PermissionError: raise HTTPException(403,"Mutual consent required")
@app.get("/v1/groups/{organizer}/{key}")
def group_status(organizer:str,key:str,user=Depends(owner),store=Depends(db)):
    try: return visible(get_group(store,user,organizer,key),user)
    except KeyError: raise HTTPException(404,"Group not found")
@app.put("/v1/groups/{organizer}/{key}/ballot")
def group_vote(organizer:str,key:str,ballot:Ballot,user=Depends(owner),store=Depends(db)):
    try: return vote(store,user,organizer,key,ballot)
    except KeyError: raise HTTPException(404,"Group not found")
    except ValueError: raise HTTPException(409,"Ballot unavailable or concurrent update")
@app.post("/v1/groups/{key}/reconcile")
def group_reconcile(key:str,user=Depends(owner),store=Depends(db)):
    try: return reconcile(store,user,key)
    except KeyError: raise HTTPException(404,"Group not found")
    except PermissionError: raise HTTPException(403,"Consent revoked")
@app.get("/v1/events")
def events(user=Depends(owner),store=Depends(db)): return store.events(user)
class DiscoveryQuery(BaseModel):
    city:str=Field(min_length=1,max_length=120)
    query:str=Field(min_length=1,max_length=500)
@app.post("/v1/discovery")
async def live_discovery(q:DiscoveryQuery,user=Depends(owner),store=Depends(db)):
    url,token=setting("DISCOVERY_URL"),setting("DISCOVERY_TOKEN")
    if not url.startswith("https://") or not token: raise HTTPException(503,"Discovery provider unavailable")
    try:
        async with httpx.AsyncClient(timeout=15,follow_redirects=False) as c:
            r=await c.post(url,json=q.model_dump(),headers={"Authorization":"Bearer "+token})
            r.raise_for_status();raw=r.json()
        if not isinstance(raw,list) or len(raw)>100: raise ValueError("Invalid catalog")
        items=[Experience.model_validate(x) for x in raw]
        for e in items: store.put(user,"catalog",e.id,e.model_dump(mode="json"))
        store.emit(user,"catalog.refreshed",{"count":len(items)})
        return {"imported":len(items),"items":items}
    except Exception: raise HTTPException(502,"Discovery failed")

from .media import MediaRender, ingest_image, render_montage, asset_path
@app.post("/v1/media/images")
async def upload_image(request:Request,user=Depends(owner),store=Depends(db)):
    # Upload is a deliberate action; the consent header acknowledges authorization.
    if request.headers.get("X-Media-Consent")!="yes": raise HTTPException(403,"Media consent required")
    payload=bytearray()
    async for part in request.stream():
        payload.extend(part)
        if len(payload)>10*1024*1024: raise HTTPException(413,"Image too large")
    try: return ingest_image(store,user,bytes(payload))
    except ValueError: raise HTTPException(422,"Invalid or unsupported image")
@app.post("/v1/media/montage")
def montage(q:MediaRender,user=Depends(owner),store=Depends(db)):
    if not q.consent: raise HTTPException(403,"Consent required")
    try: return render_montage(store,user,q)
    except KeyError: raise HTTPException(404,"Image not found")
    except Exception: raise HTTPException(503,"Rendering unavailable")
@app.get("/v1/media")
def media_list(user=Depends(owner),store=Depends(db)): return store.list(user,"media")
@app.get("/v1/media/{key}")
def media_file(key:str,user=Depends(owner),store=Depends(db)):
    record=store.get(user,"media",key)
    if not record: raise HTTPException(404,"Media not found")
    path=asset_path(user,key,record["extension"])
    if not path.is_file(): raise HTTPException(404,"Media missing")
    return FileResponse(path,media_type=record["mime"],headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})

class WatchRequest(BaseModel):
    city:str=Field(min_length=1,max_length=120)
    query:str=Field(min_length=1,max_length=500)
    interval_minutes:int=Field(ge=60,le=10080)
    consent:bool
@app.put("/v1/watch")
def watch(q:WatchRequest,user=Depends(owner),store=Depends(db)):
    if not q.consent: raise HTTPException(403,"Explicit recurring provider consent required")
    record={"id":"discovery","city":q.city,"query":q.query,"interval_minutes":q.interval_minutes,"next_due":time.time(),"enabled":True}
    store.put(user,"watch","discovery",record);return record
@app.get("/v1/watch")
def watch_status(user=Depends(owner),store=Depends(db)): return store.get(user,"watch","discovery") or {"enabled":False}
@app.delete("/v1/watch")
def watch_stop(user=Depends(owner),store=Depends(db)):
    store.delete(user,"watch","discovery");return {"enabled":False}

# Explicitly consented Meta Model API calls. No automatic external media transfer.
from .muse import MuseClient,MuseUnavailable,MuseProtocolError,enabled as muse_enabled,MODELS,IMAGE_MODEL,VOICE_MODEL
class MuseTextRequest(BaseModel):
    prompt:str=Field(min_length=1,max_length=2000)
    consent:bool
class MuseImageRequest(MuseTextRequest):
    image_id:str|None=Field(default=None,max_length=80)
def require_muse(consent):
    if not consent: raise HTTPException(403,"Explicit Meta model data transfer consent required")
    if not muse_enabled(): raise HTTPException(503,"Muse provider not enabled")
def muse_error(exc):
    if isinstance(exc,ValueError): return HTTPException(422,"Invalid model request or audio")
    return HTTPException(502,"Muse provider unavailable or invalid result")
def owner_image(store,user,key):
    record=store.get(user,"media",key)
    if not record or record["extension"]!="jpg": raise HTTPException(404,"Image not found")
    path=asset_path(user,key,"jpg")
    if not path.is_file(): raise HTTPException(404,"Image missing")
    return path.read_bytes()
@app.get("/v1/muse/status")
def muse_status(user=Depends(owner)):
    return {"enabled":muse_enabled(),"configured":bool(setting("MUSE_API_KEY")),"models":MODELS,"image":IMAGE_MODEL,"voice":VOICE_MODEL,"live_verified":False}
@app.post("/v1/muse/plans/{key}/advice")
def muse_advice(key:str,q:MuseTextRequest,user=Depends(owner),store=Depends(db)):
    require_muse(q.consent)
    p=store.get(user,"plan",key)
    if not p: raise HTTPException(404,"Plan not found")
    # Do not send profile, memory, other participants or private source notes.
    items=[{k:e[k] for k in ("id","title","kind","starts","ends","price_minor","currency","source")} for e in p["itinerary"]]
    try: return {"advice":MuseClient().plan_advice(q.prompt,items),"advisory_only":True,"plan_id":key}
    except Exception as exc: raise muse_error(exc)
@app.post("/v1/muse/images")
def muse_image(q:MuseImageRequest,user=Depends(owner),store=Depends(db)):
    require_muse(q.consent)
    source=owner_image(store,user,q.image_id) if q.image_id else None
    try:
        data=MuseClient().image(q.prompt,source)
        record=ingest_image(store,user,data)
        record.update(generated=True,model=IMAGE_MODEL)
        store.put(user,"media",record["id"],record)
        return record
    except Exception as exc: raise muse_error(exc)
@app.post("/v1/muse/images/{key}/describe")
def muse_describe(key:str,q:MuseTextRequest,user=Depends(owner),store=Depends(db)):
    require_muse(q.consent);data=owner_image(store,user,key)
    try: return {"description":MuseClient().describe(data,q.prompt),"stored":False}
    except Exception as exc: raise muse_error(exc)
@app.post("/v1/muse/voice/transcribe")
async def muse_voice(request:Request,user=Depends(owner)):
    require_muse(request.headers.get("X-Muse-Consent")=="yes")
    payload=bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload)>16*1024*1024: raise HTTPException(413,"Audio too large")
    try:
        import asyncio
        return await asyncio.to_thread(lambda: MuseClient().transcribe(bytes(payload)))
    except Exception as exc: raise muse_error(exc)

# Official Vibes product handoff; no private endpoints or automated account actions.
from .vibes import BriefRequest,brief as vibes_brief,import_video as vibes_import,VIBES_URL
@app.get("/v1/vibes/status")
def vibes_status(user=Depends(owner)):
    return {"mode":"manual_handoff","official_url":VIBES_URL,"native_api_available":False,"published":False}
@app.post("/v1/vibes/briefs")
def create_vibes_brief(q:BriefRequest,user=Depends(owner),store=Depends(db)):
    try:return vibes_brief(store,user,q)
    except PermissionError:raise HTTPException(403,"Consent required")
    except KeyError:raise HTTPException(404,"Owner plan or image not found")
@app.get("/v1/vibes/briefs/{key}")
def get_vibes_brief(key:str,user=Depends(owner),store=Depends(db)):
    record=store.get(user,"vibes_brief",key)
    if not record:raise HTTPException(404,"Brief not found")
    return record
@app.post("/v1/vibes/import")
async def import_vibes(request:Request,brief_id:str|None=None,user=Depends(owner),store=Depends(db)):
    if request.headers.get("X-Media-Consent")!="yes":raise HTTPException(403,"Media rights and consent required")
    payload=bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload)>40*1024*1024:raise HTTPException(413,"Video too large")
    try:
        import asyncio
        return await asyncio.to_thread(vibes_import,store,user,bytes(payload),brief_id)
    except KeyError:raise HTTPException(404,"Brief not found")
    except Exception:raise HTTPException(422,"Unsupported or invalid video")

@app.post("/v1/wearables/photos")
async def wearable_photo(request:Request,user=Depends(owner),store=Depends(db)):
    # Device origin is caller-declared, not hardware attested.
    if request.headers.get("X-Media-Consent")!="yes":raise HTTPException(403,"Explicit capture upload consent required")
    payload=bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload)>10*1024*1024:raise HTTPException(413,"Image too large")
    try:record=ingest_image(store,user,bytes(payload))
    except ValueError:raise HTTPException(422,"Invalid photo")
    record.update(source="wearable_client",source_verified=False)
    store.put(user,"media",record["id"],record)
    store.emit(user,"wearable.photo_saved",{"id":record["id"]})
    return record

class WearableMemory(BaseModel):
    title:str=Field(min_length=1,max_length=160)
    note:str=Field(min_length=1,max_length=4000)
    tags:list[str]=Field(default_factory=list,max_length=20)
    consent:bool
@app.post("/v1/wearables/photos/{key}/remember")
def wearable_remember(key:str,q:WearableMemory,user=Depends(owner),store=Depends(db)):
    if not q.consent:raise HTTPException(403,"Memory consent required")
    record=store.get(user,"media",key)
    if not record or record.get("source")!="wearable_client":raise HTTPException(404,"Wearable photo not found")
    mid=str(uuid.uuid4())
    m=enrich({"id":mid,"title":q.title,"note":q.note,"tags":q.tags,"category":"multimodal","media_id":key})
    store.put(user,"memory",mid,m);store.delete(user,"memory_summary","consolidated")
    return {"id":mid,"media_id":key}
