"""Opt-in recurring read-only discovery worker. No external mutation or messaging."""
import time
import logging
import httpx
from .config import setting,tokens
from .models import Experience
from .store import Store
log=logging.getLogger(__name__)
def tick(store,user,clock=None):
    now=time.time() if clock is None else clock
    watch=store.get(user,"watch","discovery")
    if not watch or not watch.get("enabled") or watch["next_due"]>now:return False
    claimed={**watch,"next_due":now+watch["interval_minutes"]*60}
    if not store.cas(user,"watch","discovery",watch,claimed):return False
    try:
        url,token=setting("DISCOVERY_URL"),setting("DISCOVERY_TOKEN")
        if not url.startswith("https://") or not token:raise ValueError("Provider not configured")
        with httpx.Client(timeout=15,follow_redirects=False) as c:
            r=c.post(url,headers={"Authorization":"Bearer "+token},json={"city":watch["city"],"query":watch["query"]})
            r.raise_for_status();raw=r.json()
        if not isinstance(raw,list) or len(raw)>100:raise ValueError("Invalid catalog")
        items=[Experience.model_validate(x) for x in raw]
        if store.get(user,"watch","discovery")!=claimed:return False
        for e in items:store.put(user,"catalog",e.id,e.model_dump(mode="json"))
        store.emit(user,"opportunity.discovered",{"count":len(items)})
    except Exception:
        store.emit(user,"opportunity.failed",{"reason":"Discovery unavailable"})
    return True
def main():
    logging.basicConfig(level=logging.INFO)
    store=Store()
    while True:
        for user in tokens():
            try:tick(store,user)
            except Exception:log.exception("Worker tick failed")
        time.sleep(30)
if __name__=="__main__":main()
