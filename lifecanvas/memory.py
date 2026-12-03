"""Owner-scoped memory, hybrid retrieval and explicit preference learning."""
import hashlib, math, re
from datetime import datetime,timezone
from collections import Counter
import httpx
from .config import setting
DIM=256
def terms(s): return re.findall(r"[\w-]+",s.casefold())
def now(): return datetime.now(timezone.utc).isoformat()
def feature_vector(text):
    """Signed feature hashing: deterministic local vector, not a trained semantic encoder."""
    vec=[0.0]*DIM
    words=terms(text)
    for word in words+[" ".join(words[i:i+2]) for i in range(len(words)-1)]:
        h=hashlib.blake2b(word.encode(),digest_size=8).digest()
        vec[int.from_bytes(h[:4],"big")%DIM]+=1 if h[4]%2 else -1
    norm=math.sqrt(sum(v*v for v in vec)) or 1
    return [v/norm for v in vec]
def remote_vector(text):
    base,key,model=(setting(n) for n in ("EMBED_BASE_URL","EMBED_API_KEY","EMBED_MODEL"))
    if not base.startswith("https://") or not key or not model: raise ValueError("Embedding provider not configured")
    with httpx.Client(timeout=15,follow_redirects=False) as c:
        r=c.post(base.rstrip("/")+"/embeddings",headers={"Authorization":"Bearer "+key},json={"model":model,"input":text})
        r.raise_for_status();v=r.json()["data"][0]["embedding"]
    if not 1<=len(v)<=8192 or not all(isinstance(x,(float,int)) and math.isfinite(x) for x in v): raise ValueError("Invalid embedding")
    norm=math.sqrt(sum(x*x for x in v)) or 1
    return [x/norm for x in v]
def content(m): return " ".join([m.get("title",""),m.get("note",""),*m.get("tags",[])])
def enrich(m):
    m={**m,"created_at":m.get("created_at") or now(),"category":m.get("category","episodic")}
    m["local_vector"]=feature_vector(content(m))
    if m.get("allow_embedding_provider"):
        m["semantic_vector"]=remote_vector(content(m));m["embedding_model"]=setting("EMBED_MODEL")
    return m
def public(m): return {k:v for k,v in m.items() if k not in ("local_vector","semantic_vector")}
def retrieve(records,query,limit=8,external=False,category=None):
    q=set(terms(query));qv=feature_vector(query);sv=remote_vector(query) if external else None;out=[]
    for m in records:
        if category and m.get("category","episodic")!=category: continue
        words=set(terms(content(m)));lexical=len(q&words)/max(1,len(q))
        vector=m.get("local_vector") or feature_vector(content(m))
        cosine=max(0,sum(a*b for a,b in zip(qv,vector)))
        stored=m.get("semantic_vector",[])
        if sv and m.get("embedding_model")==setting("EMBED_MODEL") and len(sv)==len(stored):
            cosine=max(cosine,max(0,sum(a*b for a,b in zip(sv,stored))))
        try: age=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(m.get("happened_at") or m.get("created_at") or now())).total_seconds()/86400)
        except (TypeError,ValueError): age=365
        relevance=.55*lexical+.35*cosine
        if relevance<=0: continue
        score=relevance+.06*math.exp(-age/180)+.04*m.get("importance",.5)
        out.append({**public(m),"retrieval_score":round(score,5)})
    return sorted(out,key=lambda m:(-m["retrieval_score"],m["id"]))[:limit]
def learned_preferences(store,user):
    counts=Counter()
    for f in store.list(user,"feedback"):
        for tag in f["tags"]:
            for t in terms(tag): counts[t]+=f["rating"]
    return {t:v for t,v in counts.items() if v}
def consolidate(store,user):
    records=store.list(user,"memory");counts=Counter(t.casefold() for m in records for t in m.get("tags",[]))
    summary={"id":"consolidated","source_ids":[m["id"] for m in records],"frequent_tags":[t for t,_ in counts.most_common(20)],"preferences":learned_preferences(store,user),"updated_at":now()}
    store.put(user,"memory_summary","consolidated",summary);return summary
def graph_paths(profiles,catalog,memories):
    edges={}
    def edge(a,b):
        edges.setdefault(a,set()).add(b);edges.setdefault(b,set()).add(a)
    for i,p in enumerate(profiles):
        for t in p.get("interests",[]): edge(("person",str(i)),("tag",t.casefold()))
    for e in catalog:
        for t in e["tags"]: edge(("experience",e["id"]),("tag",t.casefold()))
    for m in memories:
        for t in m.get("tags",[]): edge(("memory",m["id"]),("tag",t.casefold()))
    paths=[]
    for node in sorted(edges):
        if node[0] not in ("person","memory"): continue
        for tag in sorted(edges[node]):
            for target in sorted(edges.get(tag,())):
                if target[0]=="experience":
                    paths.append([list(node),list(tag),list(target)])
                    if len(paths)>=300:return paths
    return paths
