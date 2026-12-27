import os,requests,datetime as dt
k=os.environ.get("METEOFRANCE_CLE","");print("cle presente",bool(k),"longueur",len(k),"espaces",k!=k.strip(),"points",k.count("."))
k=k.strip()
import re
print("forme: curl",k.startswith("curl"),"| Basic","Basic" in k,"| /token","/token" in k,"| espaces internes",k.count(" "),"| lignes",len(k.splitlines()),"| http",k.count("http"),"| commence par eyJ",k.startswith("eyJ"),"| hexa ou base64",bool(re.fullmatch(r"[A-Za-z0-9+/=_-]+",k)))
m=re.search(r"Basic\s+([A-Za-z0-9+/=]+)",k)
b=m[1] if m else k
print("identifiant extrait",bool(m),"longueur",len(b))
if m:
    r=requests.post("https://portail-api.meteofrance.fr/token",data={"grant_type":"client_credentials"},headers={"Authorization":"Basic "+b},timeout=60)
    j=r.json() if "json" in r.headers.get("content-type","") else {}
    print("jeton",r.status_code,"obtenu","access_token" in j,"duree",j.get("expires_in"),"erreur",j.get("error"))
    if "access_token" in j:
        k=j["access_token"];print("::add-mask::"+k)
B="https://public-api.meteofrance.fr/public/"
now=dt.datetime.now(dt.timezone.utc)
def t(u,h,**p):
    try:
        r=requests.get(B+u,headers=h,params=p,timeout=60)
        print("==",u,p,list(h),r.status_code,len(r.content),r.headers.get("content-type"),{a:b for a,b in r.headers.items() if "imit" in a.lower()});print(r.text[:1200].replace(k,"***") if k else r.text[:300]);return r
    except Exception as e:print("==",u,type(e).__name__)
import base64,json
c=k.split(".")[1];c=json.loads(base64.urlsafe_b64decode(c+"="*(-len(c)%4)))
print("expire",dt.datetime.fromtimestamp(c["exp"],dt.timezone.utc).date() if c.get("exp") else "jamais")
for a in c.get("subscribedAPIs",[]):print("API:",a.get("name"),"|",a.get("context"),"|",a.get("version"),"|",a.get("subscriptionTier"))
h={"apikey":k}
r=t("DPObs/v2/liste-stations",h)
import csv,io,time
L={l["Id_station"].strip() for l in csv.DictReader(io.StringIO(r.text),delimiter=";")}
from commun import stations
ST=[(x["station"],x["poste_suivant"] or x["poste"],x["departement"]) for x in stations()]
print("STATIONS absentes du temps reel:",[x for x in ST if x[1] not in L])
H=(now-dt.timedelta(minutes=20)).replace(minute=0,second=0,microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
print("maintenant",now)
for f in("station/horaire","station/infrahoraire-6m"):
    t("DPObs/v2/"+f,h,id_station="73054001",date=H,format="json")
for f in("paquet/horaire","paquet/infrahoraire-6m"):
    for p in("id-departement","id_departement"):
        q=requests.get(B+"DPPaquetObs/v2/"+f,headers=h,params={p:"73","format":"csv"},timeout=60)
        print("==",f,p,q.status_code,len(q.content),q.text[:700])
        if q.ok:
            z=[l for l in csv.DictReader(io.StringIO(q.text),delimiter=";") if "73054001" in l.values()]
            print("BSM lignes",len(z))
            C=[c for c in (z[0] if z else {}) if c in("t","tx","tn","htx","htn","validity_time","reference_time","insert_time","geo_id_insee","geo_id_wmo")]
            print(C)
            for l in (z if f=="paquet/horaire" else z[-6:]):print(";".join(l[c] or "" for c in C))
            break
for f in("paquet/stations/horaire","paquet/stations/infrahoraire-6m"):
    t("DPPaquetObs/v2/"+f,h,date=H,format="csv")
# 1798331816
