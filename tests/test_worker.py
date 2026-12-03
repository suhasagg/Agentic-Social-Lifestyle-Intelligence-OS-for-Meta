from lifecanvas.store import Store
from lifecanvas.worker import tick
def test_watch_claim_and_stop(tmp_path,monkeypatch):
    monkeypatch.delenv("DISCOVERY_URL",raising=False)
    s=Store(str(tmp_path/"watch.db"))
    s.put("alice","watch","discovery",{"id":"discovery","enabled":True,"city":"Delhi","query":"music","interval_minutes":60,"next_due":100})
    assert not tick(s,"alice",99)
    assert tick(s,"alice",100)
    assert not tick(s,"alice",101)
    assert s.events("alice")[0]["kind"]=="opportunity.failed"
    assert s.events("bob")==[]
    s.delete("alice","watch","discovery")
    assert not tick(s,"alice",4000)
