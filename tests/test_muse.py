import io,json,wave,base64
import httpx,pytest
from lifecanvas.muse import MuseClient,MuseProtocolError,validate_wav,MODELS
from test_runtime import client,auth
def mock_client(monkeypatch,handler):
    monkeypatch.setenv("MUSE_API_KEY","test-key")
    return MuseClient(httpx.MockTransport(handler))
def test_model_routes(monkeypatch):
    def handler(r):
        assert str(r.url)=="https://api.meta.ai/v1/chat/completions"
        assert r.headers["Authorization"]=="Bearer test-key"
        body=json.loads(r.content);assert body["model"]==MODELS["worker"]
        return httpx.Response(200,json={"choices":[{"message":{"content":"[\"dining\"]"}}]})
    assert mock_client(monkeypatch,handler).routes("dinner")==["dining"]
def test_tool_loop(monkeypatch):
    turns=[]
    def handler(r):
        body=json.loads(r.content);turns.append(body)
        assert body["model"]==MODELS["supervisor"]
        if len(turns)==1:
            msg={"tool_calls":[{"id":"call1","type":"function","function":{"name":"lookup_experience","arguments":'{"id":"a"}'}}]}
        else:
            assert body["messages"][-1]["tool_call_id"]=="call1"
            assert json.loads(body["messages"][-1]["content"])["id"]=="a"
            msg={"content":"Consider this experience; verify availability."}
        return httpx.Response(200,json={"choices":[{"message":msg}]})
    assert "verify" in mock_client(monkeypatch,handler).plan_advice("dinner",[{"id":"a"}])
def test_reject_unapproved_tool(monkeypatch):
    def handler(r):
        return httpx.Response(200,json={"choices":[{"message":{"tool_calls":[{"id":"x","function":{"name":"book","arguments":"{}"}}]}}]})
    with pytest.raises(MuseProtocolError): mock_client(monkeypatch,handler).plan_advice("book",[])
def test_image_payload(monkeypatch):
    def handler(r):
        b=json.loads(r.content);assert r.url.path=="/v1/images/generations" and b["model"]=="muse-image-1.0"
        assert b["tool_enablement"]["enable_shell"] is False
        return httpx.Response(200,json={"data":[{"b64_json":base64.b64encode(b"image").decode()}]})
    assert mock_client(monkeypatch,handler).image("park")==b"image"
def test_voice_payload(monkeypatch):
    b=io.BytesIO()
    with wave.open(b,"wb") as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b"\0\0"*160)
    def handler(r):
        assert r.url.path=="/v1/asr/transcribe"
        assert b'muse-voice-transcribe-1.0' in r.content and b'name="audio"' in r.content
        return httpx.Response(200,json={"transcript":"hello","audioDurationMs":10})
    assert mock_client(monkeypatch,handler).transcribe(b.getvalue())["transcript"]=="hello"
    with pytest.raises(ValueError): validate_wav(b"bad")
def test_consent(client,monkeypatch):
    monkeypatch.setenv("LC_MODEL_PROVIDER","muse")
    assert client.post("/v1/muse/images",json={"prompt":"park","consent":False},headers=auth()).status_code==403
    assert client.post("/v1/muse/voice/transcribe",content=b"bad",headers=auth()).status_code==403
