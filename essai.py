import os,requests,datetime as dt
k=os.environ.get("METEOFRANCE_CLE","");print("cle presente",bool(k),"longueur",len(k),"espaces",k!=k.strip(),"points",k.count("."))
k=k.strip();B="https://public-api.meteofrance.fr/public/"
now=dt.datetime.now(dt.timezone.utc)
def t(u,h,**p):
    try:
        r=requests.get(B+u,headers=h,params=p,timeout=60)
        print("==",u,p,list(h),r.status_code,len(r.content),r.headers.get("content-type"),{a:b for a,b in r.headers.items() if "imit" in a.lower()});print(r.text[:900].replace(k,"***") if k else r.text[:300]);return r
    except Exception as e:print("==",u,type(e).__name__)
for h in({"apikey":k},{"Authorization":"Bearer "+k}):
    a=t("DPObs/v1/liste-stations",h);b=t("DPPaquetObs/v1/liste-stations",h)
    if (a is not None and a.status_code!=401) or (b is not None and b.status_code!=401):break
H=(now-dt.timedelta(minutes=20)).replace(minute=0,second=0,microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
t("DPObs/v1/station/horaire",h,id_station="73054001",date=H,format="json")
t("DPObs/v1/station/infrahoraire-6m",h,id_station="73054001",date=H,format="json")
r=t("DPPaquetObs/v1/paquet/horaire",h,**{"id-departement":"73","format":"json"})
t("DPPaquetObs/v1/paquet/stations/horaire",h,date=H,format="csv")
t("DPPaquetObs/v1/paquet/infrahoraire-6m",h,**{"id-departement":"73","format":"csv"})
# essai 2
