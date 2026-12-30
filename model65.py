"""Données partagées par le client et l’aperçu. Aucun accès implicite au profil."""
import datetime as dt
import hashlib
import re
import time
from typing import NamedTuple
from urllib.parse import unquote


def midnight(stamp):
    return dt.datetime.fromtimestamp(stamp).date()


class PublicationDay(NamedTuple):
    day: dt.date
    publications: int | None
    measured: int
    active: int


def series(rows, days, today=None):
    """Un nouveau suivi ne doit pas masquer les détections des autres dépôts."""
    today=today or dt.datetime.now(dt.timezone.utc).date()
    active=[r[3].get("days",{}) for r in rows if r[2]]
    result=[]
    for offset in reversed(range(days)):
        day=today-dt.timedelta(days=offset)
        key=day.isoformat()
        samples=[s for history in active if (s:=history.get(key)) and s[0]>s[1]]
        count=sum(s[2] for s in samples) if samples else None
        result.append(PublicationDay(day,count,len(samples),len(active)))
    return result


def totals(rows, days):
    start=(dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=days-1)).isoformat()
    attempts=failed=0
    ranking=[]
    for name,_,active,meta in rows:
        if not active: continue
        samples=[v for key,v in meta.get("days",{}).items() if key>=start]
        attempts+=sum(s[0] for s in samples)
        failed+=sum(s[1] for s in samples)
        if samples:ranking.append((sum(s[2] for s in samples),name))
    return (100*(attempts-failed)/attempts if attempts else None),sorted(ranking,reverse=True)


def parse_batch(rt, text, rows):
    names={r[0].lower() for r in rows}
    valid=[]
    duplicate=invalid=0
    for part in re.split(r"[\s,;]+",text.strip()):
        if not part:continue
        try:name=rt.repo_name(part)
        except ValueError:
            invalid+=1
            continue
        if name.lower() in names:
            duplicate+=1
        else:
            names.add(name.lower())
            valid.append(name)
    return valid,duplicate,invalid


def local_info(rt, rows):
    settings=rt.preferences
    for name,_,_,meta in rows:
        key=name.lower()
        known=settings.get("installed",{}).get(key)
        if isinstance(known,(list,tuple)) and len(known)==2 and isinstance(known[1],str):
            meta["local"]=known[1]
    return rows


def status(rt,row,running=()):
    name,_,active,m=row
    if not active:return "Hors suivi","gray"
    if "unified" in m:
        u=m["unified"]
        status=u["status"]
        if status in ("Erreur de récupération","Dépôt inaccessible","Profil plein"):return status,"red"
        if status=="Quota GitHub atteint":return status,"orange"
        if name.lower() in running:return "Téléchargement","blue"
        if "préversion" in status.lower():return status,"purple"
        if status in ("À jour (stable)","Extraite","Téléchargée","Installée"):return status,"green"
        if status in ("Synchronisation en cours","Version locale plus récente","Disponible") or u["update"]:
            return status,"blue"
        return status,"gray"
    if m.get("failed"):return "Inaccessible","red"
    if name.lower() in running:return "Téléchargement","blue"
    if rt.renamed_source(name,m):return "Déplacé","orange"
    value=rt.compare_versions(m.get("local"),m.get("tag"))
    if value=="Mise à jour disponible":return "Mise à jour","orange"
    if value=="À jour":return value,"green"
    if m.get("beta"):return "Préversion","purple"
    return value,"gray"


def identified(rt,row):
    m=row[3]
    if "unified" in m:return m["unified"]["update"]
    return (row[2] and not m.get("failed") and not rt.renamed_source(row[0],m)
            and m.get("tag")!=m.get("rule",{}).get("ignore")
            and rt.compare_versions(m.get("local"),m.get("tag"))=="Mise à jour disponible")


def archive_options(rt,row):
    name,_,active,meta=row
    if not active or meta.get("failed"):return []
    files=meta.get("archives",[]) or [[meta.get("archive"),None]]
    return [(url,size) for url,size in files if rt.safe_archive(name,url) and (size is None or 0<size<=rt.cap)]


def release_archives(rt,name,tag,record):
    if record.get("tag_name")!=tag or record.get("draft"):return []
    choices=[]
    for asset in record.get("assets",[]):
        url=asset.get("browser_download_url","")
        size=asset.get("size",0)
        if asset.get("state")!="uploaded" or not 0<size<=rt.cap or not rt.safe_archive(name,url):continue
        if unquote(url.split("/releases/download/")[-1].rsplit("/",1)[0])==tag:
            choices.append([url,size])
    return choices


def release_link(rt,row):
    name=row[0]
    link=row[3].get("url")
    if link and rt.valid_link(link,False):return link
    return "https://github.com/"+name+"/releases"


def event_source(rt,entry):
    for line in entry[3].splitlines():
        if rt.valid_link(line,False):
            return "/".join(line.split("/")[3:5]),line
    return entry[2],""


def event_type(text):
    for needle,kind in [("retirée","Retrait"),("préversion","Préversion"),("fichiers","Fichiers"),
                        ("stable","Publication"),("inaccessible","Indisponibilité"),("rétabli","Rétablissement")]:
        if needle in text.lower():return kind
    return "Autre"


ARCHIVE_KEYS=("extract","delete_zip","open_folder","keep_versions")


def portable(settings):
    result={"format":2}
    for key in ("notify","notify_failure","background","minimize","auto_open")+ARCHIVE_KEYS:
        result[key]=bool(settings.get(key,key in ("background","minimize","notify")+ARCHIVE_KEYS))
    for key,default in (("parallel",2),("retention",60),("bandwidth",0)):
        result[key]=int(settings.get(key,default))
    result["accent"]=settings.get("accent","#64e4c1")
    if not re.fullmatch("#[0-9A-Fa-f]{6}",result["accent"]):raise ValueError()
    return result


def validate(data,rt):
    if not isinstance(data,dict):raise ValueError()
    if data.get("format")==1:return rt.import_settings(data)
    if data.get("format")==2:
        data={**dict.fromkeys(ARCHIVE_KEYS,True),**data}
    if (data!=portable(data) or type(data.get("format"))!=int or
            any(type(data[k])!=bool for k in ("notify","notify_failure","background","minimize","auto_open")+ARCHIVE_KEYS) or
            any(type(data[k])!=int for k in ("parallel","bandwidth","retention")) or
            data["retention"] not in (30,60,90) or not 1<=data["parallel"]<=4 or not 0<=data["bandwidth"]<=500):
        raise ValueError()
    return {k:v for k,v in data.items() if k!="format"}


def detail_data(rt,name):
    base="https://api.github.com/repos/"+rt.repo_name(name)
    info=rt.read_url(base)
    if info.get("private") is not False:raise ValueError()
    records=rt.read_url(base+"/releases?per_page=20",8000000)
    return info.get("description") or "Aucune description.",[
        r for r in records if r.get("published_at") and not r.get("draft")]


def avatar(rt,name):
    """Cache chiffré et borné. Aucun nom de propriétaire dans les chemins."""
    owner=rt.repo_name(name).split("/")[0].lower()
    target=rt.root/("avatar-"+hashlib.sha256(owner.encode()).hexdigest()[:24]+".dat")
    if target.is_file() and time.time()-target.stat().st_mtime<604800:
        return rt.protect(target.read_bytes(),True)
    with rt.build_opener(rt.NoRedirect).open("https://avatars.githubusercontent.com/"+owner+"?s=80",timeout=8) as response:
        raw=response.read(256001)
    if len(raw)>256000 or not raw.startswith((b"\x89PNG",b"\xff\xd8")):raise ValueError()
    target.write_bytes(rt.protect(raw))
    return raw


def fake(rt):
    now=int(time.time())
    stamp,rows,_=rt.demo_data(now)
    today=dt.datetime.now(dt.timezone.utc).date()
    alerts=[]
    previous={}
    for i,(name,star,active,m) in enumerate(rows):
        if i in (0,1,3,6):m["local"]="0.9.0"
        elif i in (4,5,8,11,13):m["local"]=m["tag"]
        m["url"]=f"https://github.com/{name}/releases/tag/"+m["tag"]
        m["failed"]=i==12
        if m.get("archive"):m["archives"]=[[m["archive"],(8+i*7)*1048576]]
        if i==1:m["archives"].append([m["archive"].replace("exemple.zip","portable.zip"),9142549])
        m["days"]={(today-dt.timedelta(days=d)).isoformat():[12 if not d else 48,int(i==12 and not d),
            int((i+d*3)%15 < (2,4,3,7,5,2,4,3,1,2)[d%10])] for d in range(30)}
        if i<9:
            alerts.append([str(i),now-(i*i+1)*3600,name.split("/")[1],
                           ("Préversion" if m["beta"] else "Version stable")+" · "+m["tag"]+"\n"+m["summary"]+"\n"+m["url"]])
        if i in (4,9,13):
            previous[m["archive"]]=[now-i*2180,"Terminé","simulation","",m["archives"][0][1],"Validée"]
    return stamp,rows,alerts,previous


def fake_details(row):
    name,_,_,m=row
    return "Dépôt de démonstration • Toutes les données restent sur ce PC.",[
        dict(tag_name=tag,published_at=m.get("published",""),html_url=m.get("url"),
             body="## Nouveautés\n- Improved performance\n- Fixed a crash on startup\n\n**Version de démonstration**",
             assets=[dict(name=unquote(url.split("/")[-1]),size=size,download_count=120+i,
                          state="uploaded",browser_download_url=url) for url,size in m.get("archives",[])] if not i else [])
        for i,tag in enumerate([m.get("tag"),"v0.9.0","v0.8.2"]) if tag]
