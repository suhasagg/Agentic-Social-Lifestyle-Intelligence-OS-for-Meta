import io,shutil
import pytest
from PIL import Image
from test_runtime import client,auth,B
def test_private_media(client,monkeypatch,tmp_path):
    monkeypatch.setenv("LC_MEDIA_DIR",str(tmp_path/"media"))
    b=io.BytesIO();Image.new("RGB",(100,100),"red").save(b,format="PNG")
    assert client.post("/v1/media/images",content=b.getvalue(),headers=auth()).status_code==403
    h={**auth(),"X-Media-Consent":"yes"}
    r=client.post("/v1/media/images",content=b.getvalue(),headers=h)
    assert r.status_code==200
    path="/v1/media/"+r.json()["id"]
    assert client.get(path,headers=auth()).status_code==200
    assert client.get(path,headers=auth(B)).status_code==404
    if shutil.which("ffmpeg"):
        m=client.post("/v1/media/montage",json={"image_ids":[r.json()["id"]],"seconds_per_image":1,"consent":True},headers=auth())
        assert m.status_code==200
        video=client.get("/v1/media/"+m.json()["id"],headers=auth())
        assert video.status_code==200 and b"ftyp" in video.content[:32]
