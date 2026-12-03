"""Persisted consented ballots and constraint reconciliation; no synthetic participant votes."""
from datetime import datetime
from uuid import uuid4
from pydantic import BaseModel,Field,model_validator
from typing import Literal
from .models import PlanRequest
from .memory import now
class Ballot(BaseModel):
    decision:Literal["accept","decline","counter"]
    budget_minor:int|None=Field(default=None,ge=0,le=100000000)
    starts:datetime|None=None
    ends:datetime|None=None
    @model_validator(mode="after")
    def dates(self):
        if (self.starts and self.starts.utcoffset() is None) or (self.ends and self.ends.utcoffset() is None): raise ValueError("Timezone required")
        if self.starts and self.ends and self.ends<=self.starts: raise ValueError("Invalid window")
        if self.decision=="counter" and self.budget_minor is None and not self.starts and not self.ends: raise ValueError("Counter requires a constraint")
        return self
def consent(store,a,b):
    p=store.get(b,"profile","self")
    return bool(p and p.get("sharing") and store.get(a,"consent",b) and store.get(b,"consent",a))
def create(store,user,q):
    members=sorted(set(q.members)-{user})
    if not members or not all(consent(store,user,m) for m in members): raise PermissionError("Mutual consent required")
    key=str(uuid4());g={"id":key,"owner":user,"request":q.model_dump(mode="json"),"members":members,"ballots":{},"status":"open","created_at":now()}
    store.insert(user,"group",key,g);store.emit(user,"group.created",{"group_id":key})
    for m in members: store.emit(m,"group.invited",{"group_id":key,"organizer":user})
    return g
def get(store,user,organizer,key):
    g=store.get(organizer,"group",key)
    if not g or (user!=organizer and (user not in g["members"] or not consent(store,organizer,user))): raise KeyError("Group not found")
    return g
def visible(g,user):
    return g if user==g["owner"] else {**g,"ballots":{user:g["ballots"][user]} if user in g["ballots"] else {}}
def vote(store,user,organizer,key,ballot):
    g=get(store,user,organizer,key)
    if user not in g["members"] or g["status"]!="open": raise ValueError("Not an open member ballot")
    updated={**g,"ballots":{**g["ballots"],user:ballot.model_dump(mode="json")}}
    if not store.cas(organizer,"group",key,g,updated): raise ValueError("Concurrent update; retry")
    store.emit(organizer,"group.ballot",{"group_id":key});return visible(updated,user)
def reconcile(store,user,key):
    g=get(store,user,user,key)
    if not all(consent(store,user,m) for m in g["members"]): raise PermissionError("Consent revoked")
    if set(g["ballots"])!=set(g["members"]): return {"status":"waiting","missing":sorted(set(g["members"])-set(g["ballots"]))}
    if any(b["decision"]=="decline" for b in g["ballots"].values()): return {"status":"declined"}
    q=dict(g["request"]);starts=[datetime.fromisoformat(q["starts"])];ends=[datetime.fromisoformat(q["ends"])];budgets=[q["budget_minor"]]
    for b in g["ballots"].values():
        if b["starts"]: starts.append(datetime.fromisoformat(b["starts"]))
        if b["ends"]: ends.append(datetime.fromisoformat(b["ends"]))
        if b["budget_minor"] is not None: budgets.append(b["budget_minor"])
    if max(starts)>=min(ends): return {"status":"conflict","reason":"No shared time window"}
    q.update(starts=max(starts).isoformat(),ends=min(ends).isoformat(),budget_minor=min(budgets))
    return {"status":"constraints_reconciled","request":PlanRequest.model_validate(q).model_dump(mode="json"),"note":"Final itinerary still requires participant agreement."}
