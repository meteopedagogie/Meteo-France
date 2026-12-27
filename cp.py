import requests
def t(u):
    try:
        r=requests.get(u,timeout=60);print("==",u,r.status_code,len(r.content),r.headers.get("last-modified"));return r if r.ok else None
    except Exception as e:print("==",u,type(e).__name__)
r=t("https://sites.ecmwf.int/data/c3sci/era5-daily/data/README.txt")
if r:print(r.text[:4000])
for f in("2t_global","sst_60S-60N_ocean"):
    r=t(f"https://sites.ecmwf.int/data/climatepulse/data/series/era5_daily_series_{f}.csv")
    if r:
        l=r.text.splitlines();print("\n".join(l[:22]));print("...");print("\n".join(l[-4:]))
