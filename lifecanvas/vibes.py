"""Public Vibes handoff. No undocumented API, account cookies or automated publishing."""
import json,re,uuid,subprocess,tempfile,os
from pathlib import Path
from pydantic import BaseModel,Field
from .media import asset_path
from .memory import now
VIBES_URL="https://ai.meta.com/vibes/"
class BriefRequest(BaseModel):
    plan_id:str|None=Field(default=None,max_length=80)
    prompt:str=Field(min_length=1,max_length=2000)
    style:str=Field(default="cinematic travel diary",max_length=120)
    image_ids:list[str]=Field(default_factory=list,max_length=12)
    consent:bool
def brief(store,owner,q):
    if not q.consent: raise PermissionError("Consent required")
    plan=store.get(owner,"plan",q.plan_id) if q.plan_id else None
    if q.plan_id and not plan: raise KeyError("Plan")
    for key in q.image_ids:
        record=store.get(owner,"media",key)
        if not record or record["extension"]!="jpg":raise KeyError("Image")
    shots=(plan or {}).get("creator",{}).get("storyboard",[])[:6]
    prompt=q.prompt+"\nVisual style: "+q.style+"\nVertical 9:16; preserve source permissions and disclose AI-generated imagery where applicable."
    if shots: prompt+="\nSuggested scenes:\n"+"\n".join(str(s.get("scene",""))[:200] for s in shots)
    result={"id":str(uuid.uuid4()),"prompt":prompt,"image_ids":q.image_ids,"plan_id":q.plan_id,"vibes_url":VIBES_URL,"status":"prepared_for_manual_handoff","created_at":now(),"published":False}
    store.put(owner,"vibes_brief",result["id"],result)
    return result
def import_video(store,owner,data,brief_id):
    # User supplies an exported video; its origin cannot be attested by this service.
    if brief_id and not store.get(owner,"vibes_brief",brief_id):raise KeyError("Brief")
    if len(data)<16 or len(data)>40*1024*1024 or data[4:8]!=b"ftyp":raise ValueError("Expected MP4")
    key=str(uuid.uuid4());out=asset_path(owner,key,"mp4");out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        src=Path(tmp)/"input.mp4";dst=Path(tmp)/"normalized.mp4";src.write_bytes(data)
        # Explicit demuxer, local file only; refuse remote resources and bound probe/transcode.
        probe=subprocess.run(["ffprobe","-v","error","-protocol_whitelist","file","-f","mov","-show_entries","format=duration:stream=codec_type,width,height","-of","json",str(src)],capture_output=True,check=True,timeout=15)
        info=json.loads(probe.stdout);duration=float(info["format"]["duration"])
        videos=[s for s in info["streams"] if s.get("codec_type")=="video"]
        if not (0<duration<=60) or not videos or len(videos)>1:raise ValueError("Video must be at most 60 seconds")
        v=videos[0]
        if not(0<v["width"]<=3840 and 0<v["height"]<=3840 and v["width"]*v["height"]<=8294400):raise ValueError("Unsupported resolution")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file","-f","mov","-i",str(src),"-map","0:v:0","-map","0:a:0?","-map_metadata","-1","-map_chapters","-1","-t","60","-vf","scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-threads","2","-movflags","+faststart","-y",str(dst)],capture_output=True,check=True,timeout=120)
        if not dst.is_file() or dst.stat().st_size>40*1024*1024:raise ValueError("Output too large")
        os.replace(dst,out)
    record={"id":key,"extension":"mp4","mime":"video/mp4","created_at":now(),"source":"user_imported_video","source_verified":False,"brief_id":brief_id}
    store.put(owner,"media",key,record);store.emit(owner,"vibes.video_imported",{"id":key});return record
