"""À lancer UNE FOIS : records de chaque station de 1945 au 31/12/2024 -> donnees/records_1945-2024.json"""
import datetime as dt
import json
import os

from commun import adresses, examiner, lire, serie, stations

FIN = dt.date(2024, 12, 31)
S = stations()
urls = adresses("avant-1949")
for d, u in adresses("previous-1950").items():
    urls.setdefault(d, []).extend(u)
res = {}
for dep in sorted({s["departement"] for s in S}):
    ici = [s for s in S if s["departement"] == dep]
    postes = {p for s in ici for p in (s["poste"], s["poste_suivant"]) if p}
    tout = {p: {} for p in postes}
    for u in urls[dep]:
        for p, v in lire(u, postes).items():
            tout[p].update(v)
    for s in ici:
        x = serie(s, tout)
        ref = {}
        jours = sorted(d for d in x if d <= FIN)
        n = [0, 0]
        for d in jours:
            examiner(ref, d, *x[d])
            n[0] += x[d][0] is not None
            n[1] += x[d][1] is not None
        res[s["station"]] = {"debut": jours[0].isoformat(), "fin": jours[-1].isoformat(), "jours_tn": n[0], "jours_tx": n[1], "records": ref}
        print("SOCLE", s["station"], jours[0], jours[-1], n, "chaud", ref["chaud/a"], "froid", ref["froid/a"], len(ref), flush=True)
        # valeurs isolées : record décadaire dépassant de plus de 3 °C le suivant
        for sens, i, sg in (("chaud", 1, 1), ("froid", 0, -1)):
            g = {}
            for d in jours:
                if x[d][i] is not None:
                    g.setdefault((d.month, min((d.day - 1) // 10, 2) + 1), []).append((x[d][i] * sg, d))
            for k, v in g.items():
                v.sort(reverse=True)
                autre = next((a for a in v if a[1].year != v[0][1].year or abs((a[1] - v[0][1]).days) > 0), None)
                if autre and v[0][0] - autre[0] > 3:
                    o = v[0][1]
                    print("ISOLE", s["station"], sens, k, o, v[0][0] * sg, "suivant", autre[0] * sg, autre[1],
                          "voisins", [x.get(o + dt.timedelta(j)) for j in (-1, 0, 1)])
os.makedirs("donnees", exist_ok=True)
json.dump(res, open("donnees/records_1945-2024.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
