"""Explicitly configured external adapters. Never retry a possibly delivered mutation."""
import re
import httpx
from .config import setting

class Disabled(Exception): pass
class PendingMedia(Exception): pass

def required(*names):
    values=[setting(n) for n in names]
    if not all(values): raise Disabled("Missing provider configuration")
    return values

def numeric(value):
    if not value or not re.fullmatch(r"[0-9]{3,40}",value): raise ValueError("Invalid Meta asset or recipient ID")
    return value

def https(url):
    if not url or not url.startswith("https://"): raise ValueError("HTTPS required")
    return url

async def graph_post(client,path,body):
    version,token=required("META_GRAPH_VERSION","META_ACCESS_TOKEN")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+",version): raise ValueError("Invalid Graph API version")
    response=await client.post("https://graph.facebook.com/"+version+"/"+path,json=body,
                              headers={"Authorization":"Bearer "+token})
    response.raise_for_status()
    return response.json()

async def execute(action,key):
    kind=action["kind"]
    async with httpx.AsyncClient(timeout=httpx.Timeout(20,connect=5),follow_redirects=False) as client:
        if kind=="booking":
            url,token=required("BOOKING_URL","BOOKING_TOKEN")
            r=await client.post(https(url),json={"experience_id":action["experience_id"],"source":action["source"]},
              headers={"Authorization":"Bearer "+token,"Idempotency-Key":key})
            r.raise_for_status()
            body=r.json()
            return {"provider":"booking","reference":str(body["reference"])[:200],"provider_status":str(body.get("status","unknown"))[:100]}
        if kind=="facebook_post":
            page=numeric(required("META_PAGE_ID")[0])
            r=await graph_post(client,page+"/feed",{"message":action["text"]})
            return {"provider":"facebook","id":r["id"]}
        if kind=="instagram_reel":
            account=numeric(required("META_INSTAGRAM_ID")[0])
            version,token=required("META_GRAPH_VERSION","META_ACCESS_TOKEN")
            container=await graph_post(client,account+"/media",{"media_type":"REELS","video_url":https(action["media_url"]),"caption":action["text"]})
            cid=numeric(str(container["id"]))
            # Return the container; explicit second approval publishes only after FINISHED.
            return {"provider":"instagram","container_id":cid,"provider_status":"container_created"}
        if kind=="instagram_publish":
            account=numeric(required("META_INSTAGRAM_ID")[0])
            version,token=required("META_GRAPH_VERSION","META_ACCESS_TOKEN")
            if not re.fullmatch(r"v[0-9]+\.[0-9]+",version): raise ValueError("Invalid version")
            cid=numeric(action["container_id"])
            r=await client.get("https://graph.facebook.com/"+version+"/"+cid,params={"fields":"status_code"},headers={"Authorization":"Bearer "+token})
            r.raise_for_status()
            if r.json().get("status_code")!="FINISHED": raise PendingMedia("Media not ready")
            r=await graph_post(client,account+"/media_publish",{"creation_id":cid})
            return {"provider":"instagram","id":r["id"]}
        if kind=="whatsapp_template":
            if setting("META_WHATSAPP_ENABLED").lower()!="true": raise Disabled("WhatsApp business use case not enabled")
            phone=numeric(required("META_WHATSAPP_PHONE_ID")[0]); recipient=numeric(action["recipient"])
            r=await graph_post(client,phone+"/messages",{"messaging_product":"whatsapp","to":recipient,"type":"template",
              "template":{"name":action["template"],"language":{"code":action["language"]}}})
            return {"provider":"whatsapp","id":r["messages"][0]["id"]}
        if kind=="messenger_reply":
            page=numeric(required("META_PAGE_ID")[0])
            r=await graph_post(client,page+"/messages",{"recipient":{"id":numeric(action["recipient"])},
              "messaging_type":"RESPONSE","message":{"text":action["text"]}})
            return {"provider":"messenger","id":r["message_id"]}
        raise ValueError("Unsupported action")

async def model_draft(prompt):
    from .muse import enabled,MuseClient
    if enabled():
        import asyncio
        return await asyncio.to_thread(lambda: MuseClient().text('specialist','Draft creative text only. Do not claim actions or availability.',prompt))
    url,key,model=required("MODEL_BASE_URL","MODEL_API_KEY","MODEL_NAME")
    async with httpx.AsyncClient(timeout=30,follow_redirects=False) as c:
        r=await c.post(https(url).rstrip("/")+"/chat/completions",
          headers={"Authorization":"Bearer "+key},
          json={"model":model,"messages":[{"role":"system","content":"Draft creative text only; do not claim actions or availability."},{"role":"user","content":prompt}],"max_tokens":500})
        r.raise_for_status()
        return str(r.json()["choices"][0]["message"]["content"])[:6000]
