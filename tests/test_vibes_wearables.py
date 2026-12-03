import io
from PIL import Image
from test_runtime import client,auth,B
def test_brief(client):
    p={"prompt":"A city evening","style":"documentary","consent":False}
    assert client.post("/v1/vibes/briefs",json=p,headers=auth()).status_code==403
    p["consent"]=True
    r=client.post("/v1/vibes/briefs",json=p,headers=auth())
    assert r.status_code==200
    b=r.json()
    assert b["status"]=="prepared_for_manual_handoff" and not b["published"]
    assert client.get("/v1/vibes/briefs/"+b["id"],headers=auth(B)).status_code==404
def test_wearable_photo_memory(client,monkeypatch,tmp_path):
    monkeypatch.setenv("LC_MEDIA_DIR",str(tmp_path/"media"))
    b=io.BytesIO();Image.new("RGB",(50,50),"red").save(b,format="JPEG")
    assert client.post("/v1/wearables/photos",content=b.getvalue(),headers=auth()).status_code==403
    r=client.post("/v1/wearables/photos",content=b.getvalue(),headers={**auth(),"X-Media-Consent":"yes"})
    assert r.status_code==200
    key=r.json()["id"]
    q={"title":"Park","note":"A lovely afternoon","tags":["park"],"consent":True}
    assert client.post("/v1/wearables/photos/"+key+"/remember",json=q,headers=auth(B)).status_code==404
    assert client.post("/v1/wearables/photos/"+key+"/remember",json=q,headers=auth()).status_code==200
    memories=client.post("/v1/memory/search",json={"query":"park"},headers=auth()).json()
    assert memories[0]["media_id"]==key
def test_video_invalid(client):
    assert client.post("/v1/vibes/import",content=b"bad",headers=auth()).status_code==403
    assert client.post("/v1/vibes/import",content=b"bad",headers={**auth(),"X-Media-Consent":"yes"}).status_code==422
