from test_runtime import client,auth,B,request,event
from lifecanvas.memory import feature_vector,retrieve,enrich
def test_memory_rank():
    a=enrich({"id":"a","title":"Italian cinema","note":"Loved films","tags":["movies"]})
    b=enrich({"id":"b","title":"Hiking","note":"Mountain trek","tags":["outdoors"]})
    assert retrieve([a,b],"movies Italian")[0]["id"]=="a"
    assert len(feature_vector("films"))==256
def test_memory_session_feedback(client):
    m=client.post("/v1/memory",json={"title":"Film","note":"I enjoy movies","tags":["movies"],"category":"semantic"},headers=auth())
    assert m.status_code==200
    key=m.json()["id"]
    assert client.post("/v1/memory/search",json={"query":"movies"},headers=auth()).json()[0]["id"]==key
    assert client.post("/v1/memory/search",json={"query":"movies"},headers=auth(B)).json()==[]
    client.put("/v1/catalog",json=event(),headers=auth())
    assert client.post("/v1/feedback",json={"experience_id":"film","rating":1},headers=auth()).status_code==200
    p=client.post("/v1/plans",json={**request(),"session_id":"weekend"},headers=auth()).json()
    assert key in p["memory_refs"]
    assert client.get("/v1/runs/"+p["id"],headers=auth()).json()["checkpointed"]
    assert client.get("/v1/sessions/weekend",headers=auth()).json()["turns"][0]["plan_id"]==p["id"]
    assert client.delete("/v1/memory/"+key,headers=auth()).status_code==200
def test_group_counter(client):
    client.put("/v1/profile",json={"sharing":True,"interests":["movies"]},headers=auth(B))
    client.put("/v1/consent/bob",headers=auth())
    client.put("/v1/consent/alice",headers=auth(B))
    g=client.post("/v1/groups",json={**request(),"members":["bob"]},headers=auth()).json()
    assert client.post("/v1/groups/"+g["id"]+"/reconcile",headers=auth()).json()["status"]=="waiting"
    assert client.put("/v1/groups/alice/"+g["id"]+"/ballot",json={"decision":"counter","budget_minor":100},headers=auth(B)).status_code==200
    assert client.post("/v1/groups/"+g["id"]+"/reconcile",headers=auth()).json()["request"]["budget_minor"]==100
    client.delete("/v1/consent/alice",headers=auth(B))
    assert client.post("/v1/groups/"+g["id"]+"/reconcile",headers=auth()).status_code==403
def test_bounded_recovery(client):
    p=client.post("/v1/plans",json=request(),headers=auth()).json()
    assert not p["evaluation"]["passed"]
    assert p["recovery"]["attempts"]==2
