"""Private normalized images and real vertical H.264 photo montage rendering."""
import hashlib,io,os,re,shutil,subprocess,tempfile,uuid
from pathlib import Path
from PIL import Image,ImageOps
from pydantic import BaseModel,Field
from .config import setting
from .memory import now
Image.MAX_IMAGE_PIXELS=20_000_000
def directory(user):
    root=Path(setting("LC_MEDIA_DIR") or str(Path(setting("LC_DB") or "lifecanvas.db").parent/"media"))
    return root/hashlib.sha256(user.encode()).hexdigest()
def asset_path(user,key,extension):
    if not re.fullmatch(r"[0-9a-f-]{36}",key) or extension not in ("jpg","mp4"): raise ValueError("Invalid asset")
    return directory(user)/(key+"."+extension)
def erase_media(user):
    path=directory(user)
    if path.exists(): shutil.rmtree(path)
def ingest_image(store,user,data):
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>20_000_000: raise ValueError("Unsupported image")
            clean=ImageOps.exif_transpose(im).convert("RGB");clean.thumbnail((2160,2160))
    except Exception as exc: raise ValueError("Invalid image") from exc
    key=str(uuid.uuid4());path=asset_path(user,key,"jpg")
    path.parent.mkdir(parents=True,exist_ok=True)
    clean.save(path,"JPEG",quality=90)
    record={"id":key,"extension":"jpg","mime":"image/jpeg","width":clean.width,"height":clean.height,"created_at":now()}
    store.put(user,"media",key,record);return record
class MediaRender(BaseModel):
    image_ids:list[str]=Field(min_length=1,max_length=12)
    seconds_per_image:int=Field(default=3,ge=1,le=5)
    consent:bool
def render_montage(store,user,q):
    if not q.consent: raise ValueError("Consent required")
    key=str(uuid.uuid4());out=asset_path(user,key,"mp4");out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        d=Path(temp)
        for i,k in enumerate(q.image_ids):
            r=store.get(user,"media",k)
            if not r or r["extension"]!="jpg": raise KeyError(k)
            with Image.open(asset_path(user,k,"jpg")) as im:
                ImageOps.pad(im,(720,1280),color="#101b32").save(d/("frame%03d.jpg"%i),"JPEG",quality=90)
        command=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-framerate","1/"+str(q.seconds_per_image),"-i",str(d/"frame%03d.jpg"),"-vf","fps=25","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart","-threads","2",str(d/"out.mp4")]
        subprocess.run(command,check=True,timeout=90,capture_output=True)
        os.replace(d/"out.mp4",out)
    record={"id":key,"extension":"mp4","mime":"video/mp4","created_at":now(),"source_ids":q.image_ids}
    store.put(user,"media",key,record);store.emit(user,"media.rendered",{"id":key});return record
