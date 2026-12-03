import hashlib
import hmac
import json
import pytest
from fastapi.testclient import TestClient
from lifecanvas.api import app, LIMITS
from lifecanvas.config import tokens
from lifecanvas.store import Store

A="a"*40;B="b"*40
def auth(t=A): return {"Authorization":"Bearer "+t}
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("LC_DB",str(tmp_path/"test.db"))
    monkeypatch.setenv("LC_TOKENS",json.dumps({"alice":A,"bob":B}))
    monkeypatch.setenv("LC_EXECUTOR_USER","alice")
    monkeypatch.setenv("META_APP_SECRET","test-secret")
    tokens.cache_clear();LIMITS.clear()
    with TestClient(app) as c: yield c
    tokens.cache_clear()
def event(id="film",price=100):
    return {"id":id,"title":"Film night","kind":"entertainment","city":"Delhi","tags":["movies"],"starts":"2030-01-01T18:00:00+05:30","ends":"2030-01-01T20:00:00+05:30","price_minor":price,"currency":"INR","source":"https://example.com/event","bookable":True}
def request():
    return {"intent":"movies","city":"Delhi","starts":"2030-01-01T17:00:00+05:30","ends":"2030-01-01T23:00:00+05:30","budget_minor":200}
def test_plan_budget_and_join(client):
    for e in (event(),event("costly",300),event("overlap")):
        assert client.put("/v1/catalog",json=e,headers=auth()).status_code==200
    p=client.post("/v1/plans",json=request(),headers=auth()).json()
    assert p["evaluation"]["passed"]
    assert len(p["itinerary"])==1
    assert {"graph_rag","budget","entertainment","dining","trust"}<=set(p["agents"])
    assert client.get("/v1/plans/"+p["id"],headers=auth(B)).status_code==404
def test_consent(client):
    q={**request(),"members":["bob"]}
    assert client.post("/v1/plans",json=q,headers=auth()).status_code==403
    client.put("/v1/profile",json={"sharing":True,"interests":["movies"]},headers=auth(B))
    client.put("/v1/consent/bob",headers=auth())
    client.put("/v1/consent/alice",headers=auth(B))
    assert client.post("/v1/plans",json=q,headers=auth()).status_code==200
    client.delete("/v1/consent/alice",headers=auth(B))
    assert client.post("/v1/plans",json=q,headers=auth()).status_code==403
def test_approval_once(client,monkeypatch):
    import lifecanvas.api as api
    calls=[]
    async def fake(action,key):
        calls.append(key);return {"reference":"one"}
    monkeypatch.setattr(api,"execute",fake)
    client.put("/v1/catalog",json=event(),headers=auth())
    p=client.post("/v1/actions",json={"kind":"booking","experience_id":"film"},headers=auth()).json()
    assert calls==[]
    path="/v1/actions/"+p["id"]+"/approve"
    assert client.post(path,headers=auth(B)).status_code==404
    assert client.post(path,headers=auth()).json()["state"]=="completed"
    assert client.post(path,headers=auth()).status_code==409
    assert calls==[p["id"]]
def test_webhook(client):
    b=b'{"entry":[]}'
    assert client.post("/webhooks/meta",content=b).status_code==403
    sig="sha256="+hmac.new(b"test-secret",b,hashlib.sha256).hexdigest()
    h={"X-Hub-Signature-256":sig}
    assert client.post("/webhooks/meta",content=b,headers=h).json()["new"]
    assert not client.post("/webhooks/meta",content=b,headers=h).json()["new"]
def test_capture_requires_consent(client):
    assert client.post("/v1/capture",json={"context":"photo description","consent":False},headers=auth()).status_code==403
def test_auth(client):
    assert client.get("/v1/catalog").status_code==401
