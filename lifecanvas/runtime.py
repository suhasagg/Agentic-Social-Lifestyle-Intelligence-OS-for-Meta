"""Native LangGraph checkpoints for solo runs; owner-scoped session context."""
from contextlib import contextmanager
from uuid import uuid4
import hashlib,json,httpx
from .graph import build,GRAPH
from .memory import retrieve,learned_preferences,now
from .config import setting
from .knowledge import rebuild
@contextmanager
def saver(store):
    if store.dsn:
        from langgraph.checkpoint.postgres import PostgresSaver
        with PostgresSaver.from_conn_string(store.dsn) as s:
            s.setup();yield s
    else:
        from langgraph.checkpoint.sqlite import SqliteSaver
        with SqliteSaver.from_conn_string(store.path) as s: yield s
def thread_id(user,key): return hashlib.sha256(user.encode()).hexdigest()+":"+key
def model_routes(intent):
    from .muse import enabled,MuseClient,KINDS
    if enabled():
        try: return MuseClient().routes(intent)
        except Exception: return KINDS
    kinds=["dining","entertainment","travel","social","immersive","commerce"]
    base,key,name=(setting(n) for n in ("MODEL_BASE_URL","MODEL_API_KEY","MODEL_NAME"))
    if not base.startswith("https://") or not key or not name: return kinds
    try:
        with httpx.Client(timeout=12,follow_redirects=False) as c:
            r=c.post(base.rstrip("/")+"/chat/completions",headers={"Authorization":"Bearer "+key},
                json={"model":name,"messages":[{"role":"system","content":"Return only a JSON array of relevant categories from "+str(kinds)+". Include all relevant categories. No tool calls."},{"role":"user","content":intent}],"max_tokens":100})
            r.raise_for_status();raw=json.loads(r.json()["choices"][0]["message"]["content"])
            if isinstance(raw,list) and raw and all(isinstance(x,str) and x in kinds for x in raw): return sorted(set(raw))
    except Exception: pass
    return kinds
def initial(store,user,q,profiles):
    history=store.get(user,"session",q.get("session_id") or "") or {}
    previous=history.get("turns",[])[-4:] if q.get("memory_enabled",True) else []
    query=q["intent"]+" "+" ".join(t["intent"] for t in previous)
    selected=retrieve(store.memory_candidates(user,query),query) if q.get("memory_enabled",True) else []
    catalog=store.list(user,"catalog")
    matches=rebuild(user,profiles,catalog,selected) if not q.get("members") else None
    return {"request":q,"profiles":profiles,"catalog":catalog,"external_graph_matches":matches,
            "memories":[{k:v for k,v in m.items() if k not in ("note","media_url")} for m in selected],
            "prior":previous,"preference_weights":learned_preferences(store,user) if q.get("memory_enabled",True) else {},
            "routes":model_routes(q["intent"]) if q.get("model_routing") else [],"candidates":[],"insights":[],"attempts":0}
class RunFailed(Exception):
    def __init__(self,key): self.key=key
def execute_run(store,user,q,profiles,key=None):
    key=key or str(uuid4());run=store.get(user,"run",key)
    if run:
        if run["status"]!="failed" or run["request"]!=q: raise ValueError("Run not resumable")
        claimed={**run,"status":"running"}
        if not store.cas(user,"run",key,run,claimed): raise ValueError("Run already claimed")
    else:
        claimed={"id":key,"status":"running","request":q,"created_at":now(),"checkpointed":not bool(q.get("members"))}
        if not store.insert(user,"run",key,claimed): raise ValueError("Duplicate run")
    try:
        state=initial(store,user,q,profiles)
        if claimed["checkpointed"]:
            with saver(store) as cp:
                graph=build(cp);config={"configurable":{"thread_id":thread_id(user,key)}}
                snap=graph.get_state(config)
                if run and snap.next: result=graph.invoke(None,config)
                elif run and snap.values and "creator" in snap.values: result=snap.values
                else: result=graph.invoke(state,config)
        else: result=GRAPH.invoke(state)
        public={k:result[k] for k in ("itinerary","score","evaluation","creator","recovery")}
        public.update({"agents":sorted({i["agent"] for i in result["insights"]}|{"supervisor","evaluator","recovery","creator"}),
                       "id":key,"memory_refs":[m["id"] for m in result["memories"]],"routes":result.get("routes",[])})
        store.put(user,"plan",key,public)
        if q.get("session_id") and q.get("memory_enabled",True):
            sid=q["session_id"];history=store.get(user,"session",sid) or {"id":sid,"turns":[]}
            turns=[t for t in history["turns"] if t["plan_id"]!=key]
            turns.append({"intent":q["intent"],"plan_id":key,"at":now()})
            store.put(user,"session",sid,{"id":sid,"turns":turns[-20:]})
        store.audit(user,"plan_created",key);store.emit(user,"plan.completed",{"plan_id":key})
        store.put(user,"run",key,{**claimed,"status":"completed"})
        return public
    except Exception:
        store.cas(user,"run",key,claimed,{**claimed,"status":"failed"})
        raise RunFailed(key)
def purge_checkpoints(store,user):
    runs=[r for key in store.all_ids(user,"run") if (r:=store.get(user,"run",key)) is not None]
    if any(r["status"]=="running" for r in runs): raise ValueError("Active run")
    with saver(store) as cp:
        for r in runs:
            if r.get("checkpointed"): cp.delete_thread(thread_id(user,r["id"]))
    for r in runs: store.delete(user,"run",r["id"])
