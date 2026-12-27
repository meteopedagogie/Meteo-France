import csv,requests,time,math,gzip,datetime as dt
M=["ecmwf_ifs025","icon_seamless","gfs_seamless"]
V=[f"temperature_2m_previous_day{k}" for k in (4,5)]
S=requests.Session();out=[]
ST=list(csv.DictReader(open("st.csv",encoding="utf-8")))
for a,b in (("2025-01-01","2025-06-30"),("2025-07-01","2025-12-31"),("2026-01-01","2026-06-30"),("2026-07-01","2026-12-25")):
  for i in range(0,50,5):
    L=ST[i:i+5]
    for e in range(8):
        try:
            r=S.get("https://previous-runs-api.open-meteo.com/v1/forecast",params=dict(latitude=",".join(x["lat"] for x in L),longitude=",".join(x["lon"] for x in L),hourly=",".join(V),models=",".join(M),start_date=a,end_date=b,timezone="GMT"),timeout=90)
        except requests.RequestException as x:
            print(type(x).__name__,flush=True);time.sleep(20);continue
        if r.ok:break
        print(r.status_code,r.text[:150],flush=True);time.sleep(65)
    r.raise_for_status()
    for s,j in zip(L,r.json()):
        h=j["hourly"];t=h["time"]
        if i==0 and s is L[0]:print(list(h),j["elevation"])
        for m in M:
            for k,v in zip((4,5),V):
                x=h[f"{v}_{m}"]
                for p in range(0,len(t),24):
                    # Tx 06h->06h le lendemain ; Tn 18h la veille->18h (UTC)
                    X=x[p+6:p+31];N=x[max(0,p-6):p+19]
                    f=lambda z,g:g(z) if len(z)>=24 and None not in z else ""
                    out.append((s["station"],t[p][:10],m,k,f(N,min),f(X,max)))
    print(a,i,flush=True);time.sleep(5)
with gzip.open("hist.csv.gz","wt",encoding="utf-8") as f:csv.writer(f).writerows(out)
print("LIGNES",len(out),"vides",sum(1 for o in out if o[5]==""))
