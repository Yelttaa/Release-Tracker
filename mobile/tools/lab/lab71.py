"""Recette HTTPS indépendante. Uniquement des sources fictives et un ZIP texte en mémoire."""
import hashlib
import io
import json
import re
import secrets
import sys
import time
import threading
import uuid
import zipfile
import subprocess
from pathlib import Path
from urllib.request import build_opener,Request
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import windows
from unified71 import Client,read_private,save_private

lab=windows.HERE/".local"/"lab71"
require=windows.require


def payload():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr(zipfile.ZipInfo("exemple/notice.txt"),"Publication de laboratoire\n")
        z.writestr(zipfile.ZipInfo("exemple/sub/data.txt"),"Version 1.2.0\n")
    return buf.getvalue()


def sources():
    def source(name,index):
        return dict(repo="demo/"+name,star=index==1,bootstrap=[
            dict(id=800+index,tag_name="v1.2.0",published_at="2026-01-03T08:00:00Z",
                 body="Prise en charge des profils de démonstration.",assets=[
                   dict(id=500+index,name="exemple.zip",size=len(payload()))]),
            dict(id=900+index,tag_name="v1.1.0",published_at="2026-01-02T08:00:00Z",
                 body="Amélioration des menus.",assets=[])])
    return [source("orbite",1),source("prisme",2),source("azur",3)]


class ZipStream(io.BytesIO):
    status=200
    headers={}


class Lab(windows.Transport):
    def __init__(self):
        cfg=read_private(lab/"identity.bin")
        require(re.fullmatch(r"https://rt-unified-lab-[0-9a-f]{10}\.[a-z0-9-]+\.workers\.dev",cfg["origin"]))
        super().__init__(cfg["origin"],cfg["credential"])

    def resolve(self,cmd):
        require(cmd["kind"]=="download" and cmd["tag"]=="v1.2.0" and cmd["file"]=="exemple.zip")
        return "fixture","sha256:"+hashlib.sha256(payload()).hexdigest()

    def stream(self,url,offset=0):
        require(url=="fixture" and not offset)
        return ZipStream(payload())


def agent(api):
    approved=[dict(repo=r["repo"],star=r["star"]) for r in sources()]
    return windows.Agent(lab/"agent",api,approved,can_open=False)


def test():
    api=Lab()
    origin=api.origin
    cookie=""
    def mobile(path,data=None,expected=200,use=True):
        nonlocal cookie
        req=Request(origin+"/api/"+path,data=None if data is None else json.dumps(data).encode(),headers={
            "User-Agent":"Release-Tracker-Mobile","X-RT-Client":"mobile","Origin":origin,"Cookie":cookie if use else "","Content-Type":"application/json"})
        try:
            with build_opener(windows.NoRedirect()).open(req,timeout=15) as result:
                require(result.status==expected)
                if path=="join":
                    value=result.headers.get("set-cookie","")
                    require(all(k in value for k in ("Secure","HttpOnly","SameSite=Strict")))
                    cookie=value.split(";")[0]
                return json.loads(result.read(1048576))
        except HTTPError as err:
            err.close()
            if err.code!=expected:raise
    def action(kind,target="",value=None,expected=200):
        return mobile("action",dict(kind=kind,target=target,value=value,stamp=int(time.time()*1000),nonce=str(uuid.uuid4())),expected)
    def repo():
        return next(r for r in mobile("state")["repos"] if r["slug"]=="orbite")
    mobile("state",expected=401)
    mobile("pc",{},403)
    status=api.send(op="status")
    require(not status["githubConfigured"] and not status["subscriptions"])
    print("Refus anonyme sur les deux API. Aucune clé GitHub.")
    api.send(op="poll",machine="Test Windows",version="7.1",sources=sources())
    pin=api.send(op="pair")
    mobile("join",pin)
    try:
        mobile("join",pin,403,False)
        action("check",expected=403)
        item=repo()
        rid=item["id"]
        require({r["slug"] for r in mobile("state")["repos"]}=={"orbite","azur","prisme"})
        action("change",rid,dict(field="star",before=item["star"],next=not item["star"]))
        win=api.send(op="desktop")
        require(next(r for r in win["repos"] if r["id"]==rid)["star"]!=item["star"])
        api.send(op="desktop-action",kind="change",target=rid,value=dict(field="star",before=not item["star"],next=item["star"]))
        require(repo()["star"]==item["star"])
        print("Association à usage unique et favori dans les deux sens validés.")
        pref=mobile("state")["prefs"].get("installAfter")
        action("change","global",dict(field="installAfter",before=pref,next=True))
        entry=item["releases"][0]
        if not any(j["release"]==entry["id"] and j["state"]=="done" for j in win["jobs"]):
            if not win["commands"]:action("download",entry["id"])
            action("download",entry["id"],expected=409)
        pc=agent(api)
        try:
            for i in range(5):
                pc.poll()
                for task in pc.workers.values():task.join(10)
                if repo().get("downloaded"):break
            current=repo()
            require(current["downloaded"]=="v1.2.0" and current["local"]=="v1.2.0")
            j=next(j for j in pc.jobs.values() if j["state"]=="done")
            require(j["verified"] and j["removed"] and j["count"]==2 and pc.valid_folder(j))
            require(pc.folder(j).name=="orbite - v1.2.0")
            if current.get("verifiedTag") is None:require(current["localOrigin"]=="policy")
            print("Commande unique, deux fichiers texte extraits, ZIP supprimé et déclaration synchronisée.")
            import tempfile
            with tempfile.TemporaryDirectory(prefix="rt71-install-check-") as work:
                directory=Path(work)
                with zipfile.ZipFile(io.BytesIO(payload())) as archive:
                    for name in archive.namelist():
                        require(name in ("exemple/notice.txt","exemple/sub/data.txt"))
                        out=directory/name.removeprefix("exemple/")
                        out.parent.mkdir(exist_ok=True)
                        if not out.exists():
                            with out.open("xb") as f:f.write(archive.read(name))
                client=Client(pc,threading.Event())
                client.settings["installations"]={"demo/orbite":str(directory)}
                ref=next(r for r in client.load()["repos"] if r["id"]==rid)
                require(client.verify(ref)[0]=="v1.2.0")
                require(repo()["verifiedTag"]=="v1.2.0")
                raw=json.dumps(mobile("state"))
                require(str(directory) not in raw and j["proof"] not in raw and "extractedPath" not in raw)
                print("Version vérifiée sur le PC, confirmée par le relais et relue depuis la session mobile.")
            other=next(r for r in mobile("state")["repos"] if r["slug"]=="prisme")
            key=other["id"]
            action("change",key,dict(field="zipOnly",before=other.get("zipOnly"),next=True))
            try:
                entry=other["releases"][0]
                known=next((x for x in pc.jobs.values() if x["command"]["release"]==entry["id"] and
                            x["command"].get("zipOnly") and x["state"]=="done"),None)
                if not known:
                    again=any(x["release"]==entry["id"] and x["state"]=="done" for x in win["jobs"])
                    action("again" if again else "download",entry["id"])
                for _ in range(5):
                    pc.poll()
                    for task in pc.workers.values():task.join(10)
                    s=mobile("state")
                    if any(x["release"]==entry["id"] and x.get("zipOnly") and x["state"]=="done" for x in s["jobs"]):break
                done=next(x for x in pc.jobs.values() if x["command"]["release"]==entry["id"] and x["command"].get("zipOnly"))
                folder=pc.folder(done)
                require(not folder.exists() and (folder.parent/(folder.name+".zip")).read_bytes()==payload())
                require(done["verified"] and not done["extracted"] and not done["removed"])
                snap=api.send(op="desktop")
                current=next(r for r in s["repos"] if r["id"]==key)
                require(current.get("local")==other.get("local") and current.get("extracted") is False)
                require(snap["counts"]["stars"]==sum(bool(r["star"] and r["active"]) for r in s["repos"]))
                require(snap["counts"]["downloads"]==len([x for x in s["jobs"] if x["state"]=="done"]))
                print("ZIP seul conservé et vérifié, aucune extraction ou déclaration ajoutée, compteurs concordants.")
            finally:
                action("change",key,dict(field="zipOnly",before=True,next=other.get("zipOnly")))
        finally:pc.db.close()
    finally:
        action("logout")
    mobile("state",expected=401)
    print("Accès de test révoqué. Recette disponible pour l’iPhone.")


def pair():
    api=Lab()
    pin=api.send(op="pair")["pin"]
    require(re.fullmatch(r"[\w-]{43}",pin))
    subprocess.run(["node","pair.mjs"],cwd=windows.HERE,input=(api.origin+"/#pair="+pin).encode(),check=True)


if __name__=="__main__":
    try:
        require(sys.argv[1:] in [["--test"],["--pair"],["--agent"]])
        if sys.argv[1]=="--test":test()
        elif sys.argv[1]=="--pair":pair()
        else:
            import msvcrt
            with (lab/"recette.lock").open("a+b") as lock:
                lock.seek(0)
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                pc=agent(Lab())
                while True:time.sleep(pc.poll())
    except Exception as exc:
        frames=__import__("traceback").extract_tb(exc.__traceback__)
        print("Recette interrompue",type(exc).__name__,getattr(exc,"code",None),
              [(Path(f.filename).name,f.lineno) for f in frames if Path(f.filename).name in ("windows.py","lab71.py")])
        sys.exit(1)
