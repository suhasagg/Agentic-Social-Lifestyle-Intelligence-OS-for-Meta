"""Read-only agent graph; all external effects live behind the approval API."""
from datetime import datetime
from typing import Annotated, TypedDict
from operator import add
from langgraph.graph import StateGraph, START, END

class State(TypedDict, total=False):
    request: dict
    profiles: list[dict]
    catalog: list[dict]
    memories: list[dict]
    prior: list[dict]
    terms: list[str]
    candidates: Annotated[list[dict],add]
    insights: Annotated[list[dict],add]
    itinerary: list[dict]
    score: float
    evaluation: dict
    creator: dict
    recovery: dict

def words(text):
    import re
    return set(re.findall(r"[\w-]+",text.casefold()))

def supervisor(s):
    terms=words(s["request"]["intent"])
    for p in s["profiles"]:
        for tag in p.get("interests",[]): terms |= words(tag)
    return {"terms":sorted(terms)}

def graph_rag(s):
    # Explicit two-hop traversal: preference -> tag -> catalog experience.
    # Catalog is user-managed, not Meta's private graph.
    paths=[]
    for p in s["profiles"]:
        for interest in p.get("interests",[]):
            for item in s["catalog"]:
                if interest.casefold() in {t.casefold() for t in item["tags"]}:
                    paths.append({"interest":interest,"experience":item["id"],"source":item["source"]})
    return {"insights":[{"agent":"graph_rag","paths":paths[:100]}]}

def life_twin(s):
    return {"insights":[{"agent":"life_twin","interests":s["terms"],"memory_count":len(s["memories"])}]}

def social_compatibility(s):
    sets=[set(map(str.casefold,p.get("interests",[]))) for p in s["profiles"]]
    common=sorted(set.intersection(*sets)) if sets else []
    return {"insights":[{"agent":"social_compatibility","shared_interests":common,"participants":len(sets)}]}

def social_negotiation(s):
    # No assertion of calendars or other participants' approval.
    return {"insights":[{"agent":"social_negotiation","rule":"owner proposes; members must separately accept; shared budget/window only"}]}

def discovery(kind):
    def run(s):
        q=s["request"]; terms=set(s["terms"]); out=[]
        for e in s["catalog"]:
            if e["kind"]!=kind or e["city"].casefold()!=q["city"].casefold() or e["currency"]!=q["currency"]: continue
            if e["id"] in q["excluded_ids"] or e["price_minor"]>q["budget_minor"]: continue
            if datetime.fromisoformat(e["starts"])<datetime.fromisoformat(q["starts"]) or datetime.fromisoformat(e["ends"])>datetime.fromisoformat(q["ends"]): continue
            tags=words(" ".join(e["tags"])+" "+e["title"])
            per_person=[]
            for p in s["profiles"]:
                prefs=words(" ".join(p.get("interests",[])))
                per_person.append(len(tags & prefs)/max(1,len(prefs)) if prefs else 0.5)
            relevance=len(terms & tags)/max(1,len(tags))
            utility=round(1+relevance+min(per_person or [0])+sum(per_person)/max(1,len(per_person)),4)
            out.append({**e,"utility":utility})
        return {"candidates":out,"insights":[{"agent":kind,"eligible":len(out)}]}
    return run

def opportunity(s):
    return {"insights":[{"agent":"opportunity","catalog_size":len(s["catalog"]),"mode":"on-demand discovery"}]}

def budget(s):
    return {"insights":[{"agent":"budget","limit_minor":s["request"]["budget_minor"],"currency":s["request"]["currency"]}]}

def group_planner(s):
    # Bounded beam search for non-overlapping events; heuristic, not global optimum.
    candidates=sorted(s["candidates"],key=lambda e:(datetime.fromisoformat(e["starts"]),e["id"]))[:100]
    beam=[([],0,0.0)]
    for e in candidates:
        next_beam=list(beam)
        for items,cost,utility in beam:
            if len(items)>=6 or cost+e["price_minor"]>s["request"]["budget_minor"]: continue
            if items and datetime.fromisoformat(items[-1]["ends"])>datetime.fromisoformat(e["starts"]): continue
            next_beam.append((items+[e],cost+e["price_minor"],utility+e["utility"]))
        beam=sorted(next_beam,key=lambda v:(-v[2],v[1],tuple(i["id"] for i in v[0])))[:64]
    chosen,cost,utility=beam[0]
    return {"itinerary":chosen,"score":round(utility,4),"insights":[{"agent":"group_planner","total_minor":cost,"method":"beam search","travel_time_checked":False}]}

def evaluator(s):
    items=s["itinerary"]; q=s["request"]
    checks={"budget":sum(e["price_minor"] for e in items)<=q["budget_minor"],
            "non_overlap":all(datetime.fromisoformat(a["ends"])<=datetime.fromisoformat(b["starts"]) for a,b in zip(items,items[1:])),
            "provenance":all(e.get("source") for e in items),
            "nonempty":bool(items),
            "window":all(datetime.fromisoformat(q["starts"])<=datetime.fromisoformat(e["starts"])<datetime.fromisoformat(e["ends"])<=datetime.fromisoformat(q["ends"]) for e in items)}
    return {"evaluation":{"checks":checks,"passed":all(checks.values()),"limitations":["availability not confirmed","travel time not checked","participant acceptance not confirmed"]}}

def recovery(s):
    return {"recovery":{"required":not s["evaluation"]["passed"],"suggestion":"Broaden window, update catalog, or exclude disrupted experience and replan"}}

def creator(s):
    titles=[e["title"] for e in s["itinerary"]]
    return {"creator":{"caption":"A day to remember: "+", ".join(titles) if titles else "Discover your next adventure",
                       "storyboard":[{"shot":i+1,"scene":t,"duration_seconds":5} for i,t in enumerate(titles)],
                       "format":"9:16 storyboard; no video rendered"},
            "insights":[{"agent":"nostalgia","private_memory_titles":[m["title"] for m in s["memories"][-5:]]},
                        {"agent":"reels","mode":"draft only"},{"agent":"wearable","mode":"consent-based context input"},
                        {"agent":"booking","eligible_ids":[e["id"] for e in s["itinerary"] if e["bookable"]]},
                        {"agent":"trust","external_actions":"approval required"}]}

def build():
    g=StateGraph(State)
    g.add_node("supervisor",supervisor); g.add_edge(START,"supervisor")
    parallel={"graph_rag":graph_rag,"life_twin":life_twin,"social_compatibility":social_compatibility,
              "social_negotiation":social_negotiation,"opportunity":opportunity,"budget":budget,
              **{k:discovery(k) for k in ["dining","entertainment","travel","social","immersive","commerce"]}}
    for name,fn in parallel.items():
        g.add_node(name,fn); g.add_edge("supervisor",name)
    g.add_node("group_planner",group_planner);g.add_edge(list(parallel),"group_planner")
    g.add_node("evaluator",evaluator);g.add_edge("group_planner","evaluator")
    g.add_node("recovery",recovery);g.add_edge("evaluator","recovery")
    g.add_node("creator",creator);g.add_edge("recovery","creator");g.add_edge("creator",END)
    return g.compile()
GRAPH=build()
