const $=id=>document.getElementById(id);let planId="";
const value=id=>$(id).value;
async function req(method,path,body){
 const r=await fetch(path,{method,headers:{"Authorization":"Bearer "+value("token"),"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
 const data=await r.json();$("output").textContent=JSON.stringify(data,null,2);if(!r.ok)throw Error("HTTP "+r.status);return data;
}
function bind(id,fn){$(id).addEventListener("click",async()=>{const b=$(id);b.disabled=true;try{await fn()}catch(e){$("output").textContent+="\n"+e.message}finally{b.disabled=false}})}
const base=new Date();$("starts").value=new Date(base.getTime()+86400000).toISOString();$("ends").value=new Date(base.getTime()+108000000).toISOString();
bind("profile",()=>req("PUT","/v1/profile",{city:value("city"),interests:value("interests").split(",").map(x=>x.trim()).filter(Boolean),currency:value("currency"),sharing:false}));
bind("import",()=>req("PUT","/v1/catalog",JSON.parse(value("catalog"))));
bind("list",()=>req("GET","/v1/catalog"));
bind("plan",async()=>{const p=await req("POST","/v1/plans",{intent:value("intent"),city:value("city"),starts:value("starts"),ends:value("ends"),budget_minor:Number(value("budget")),currency:value("currency")});planId=p.id;$("cards").replaceChildren();for(const e of p.itinerary){const card=document.createElement("div");card.className="event";const title=document.createElement("strong");title.textContent=e.title;const info=document.createElement("p");info.textContent=e.starts+" · "+e.currency+" "+e.price_minor+" minor units";const a=document.createElement("a");a.href=e.source;a.rel="noopener noreferrer";a.target="_blank";a.textContent="Catalog source";card.append(title,info,a);$("cards").append(card)}});
bind("memory",()=>req("POST","/v1/memory",{title:value("memory-title"),note:value("memory-note")}));
bind("draft",()=>req("POST","/v1/creator/"+encodeURIComponent(planId)));
bind("propose",async()=>{const a=await req("POST","/v1/actions",JSON.parse(value("action")));$("action-id").value=a.id});
bind("status",()=>req("GET","/v1/actions/"+encodeURIComponent(value("action-id"))));
bind("approve",async()=>{const key=encodeURIComponent(value("action-id"));const a=await req("GET","/v1/actions/"+key);if(a.state==="pending"&&confirm("Approve this external action?\n"+JSON.stringify(a.body,null,2)))await req("POST","/v1/actions/"+key+"/approve")});
bind("reject",()=>req("POST","/v1/actions/"+encodeURIComponent(value("action-id"))+"/reject"));
bind("publish",async()=>{const a=await req("POST","/v1/actions/"+encodeURIComponent(value("action-id"))+"/prepare-publish");$("action-id").value=a.id});

let vibesBrief=null;
bind("vibes-create",async()=>{vibesBrief=await req("POST","/v1/vibes/briefs",{prompt:value("vibes-prompt"),style:value("vibes-style"),plan_id:value("vibes-plan")||null,consent:$("vibes-consent").checked})});
bind("vibes-copy",async()=>{if(!vibesBrief)throw Error("Prepare a brief first");await navigator.clipboard.writeText(vibesBrief.prompt);$("output").textContent="Creative prompt copied. Paste into official Vibes studio."});
bind("vibes-import",async()=>{const file=$("vibes-file").files[0];if(!file||!$("vibes-consent").checked)throw Error("Select an authorized MP4 and confirm consent");if(file.size>40*1024*1024)throw Error("File exceeds 40 MiB");const path="/v1/vibes/import"+(vibesBrief?"?brief_id="+encodeURIComponent(vibesBrief.id):"");const r=await fetch(path,{method:"POST",headers:{"Authorization":"Bearer "+value("token"),"X-Media-Consent":"yes","Content-Type":"video/mp4"},body:file});const d=await r.json();$("output").textContent=JSON.stringify(d,null,2);if(!r.ok)throw Error("HTTP "+r.status)});
