"""Records possibles aujourd'hui et les 3 jours suivants : prévisions de 3 modèles, corrigées station par station, comparées aux records."""
import csv
import datetime as dt
import json
import os
import statistics
import time

import requests

from commun import examiner, stations
from records import ORDRE, charger, date_fr, nb, periode

MODELES = {"meteofrance_seamless": "Météo-France (AROME/ARPEGE)", "ecmwf_ifs": "européen (IFS)", "icon_eu": "allemand (ICON-EU)"}
API = "https://previous-runs-api.open-meteo.com/v1/forecast"
# à 4 et 5 jours : modèles qui vont assez loin, et record annoncé seulement si tous le dépassent d'au moins 1 °C
LOINTAINS = {"ecmwf_ifs025": "européen (IFS)", "icon_seamless": "allemand (ICON)", "gfs_seamless": "américain (GFS)"}
MARGE = 1.0
SORTIE, HISTO = "donnees/previsions_records.csv", "donnees/historique_previsions.csv"
DEB, FIN = "<!-- PREVISIONS -->", "<!-- /PREVISIONS -->"
NIVEAUX = {3: "🟥 Probable", 2: "🟧 Possible", 1: "🟨 À surveiller"}
JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()


def telecharger(modeles, echeances):
    """{(station, modele, echeance): {date: (tn, tx)}} ; échéance = nombre de jours d'avance"""
    with open("carto/stations_carte.csv", encoding="utf-8") as f:
        S = list(csv.DictReader(f))
    F, VAR = {}, {0: "temperature_2m", **{k: f"temperature_2m_previous_day{k}" for k in echeances if k}}
    for i in range(0, len(S), 10):
        lot = S[i:i + 10]
        p = dict(latitude=",".join(s["lat"] for s in lot), longitude=",".join(s["lon"] for s in lot), hourly=",".join(VAR.values()),
                 models=",".join(modeles), past_days=38, forecast_days=max(echeances) + 2, timezone="GMT")
        for essai in range(5):
            try:
                r = requests.get(API, params=p, timeout=60)
                r.raise_for_status()
                break
            except requests.RequestException as e:
                print(f"Open-Meteo, essai {essai + 1} : {type(e).__name__} {getattr(e.response, 'status_code', '')}", flush=True)
                if essai == 4:
                    raise
                time.sleep(30)
        for s, j in zip(lot, r.json()):
            h = j["hourly"]
            for m in modeles:
                for k, v in VAR.items():
                    x, res = h[f"{v}_{m}"], {}
                    for q in range(0, len(x), 24):
                        # comme Météo-France : Tn de 18 h la veille à 18 h, Tx de 6 h à 6 h le lendemain (UTC)
                        n, c = x[max(0, q - 6):q + 19], x[q + 6:q + 31]
                        res[dt.date.fromisoformat(h["time"][q][:10])] = tuple(
                            f(z) if len(z) == 25 and None not in z else None for f, z in ((min, n), (max, c)))
                    F[s["station"], m, k] = res
    return F


def correction(prevu, observe, i):
    """Écart médian observé − prévu sur les 30 derniers jours connus."""
    e = [observe[d][i] - v[i] for d, v in sorted(prevu.items()) if v[i] is not None and observe.get(d, (None, None))[i] is not None]
    return statistics.median(e[-30:]) if len(e) >= 15 else None


def avec_direct(X, auj):
    """Ajoute les jours terminés que seules les mesures en direct connaissent."""
    if os.path.exists("donnees/direct.csv"):
        with open("donnees/direct.csv", encoding="utf-8") as f:
            for l in csv.DictReader(f):
                d = dt.date.fromisoformat(l["date"])
                if d < auj and d not in X[l["station"]]:
                    X[l["station"]][d] = tuple(float(l[c]) if l[c] and int(l[h]) >= 22 else None for c, h in
                                               (("tn_provisoire", "heures_tn"), ("tx_provisoire", "heures_tx")))
    return X


def analyser(F, X, socle, noms, auj, modeles=MODELES, echeances=(0, 1, 2, 3), marge=0):
    A, complets = [], 0
    for n in noms:
        ref = {k: list(v) for k, v in socle[n]["records"].items()}
        for d in sorted(X[n]):
            if d < auj:
                examiner(ref, d, *X[n][d])
        for k in echeances:
            d = auj + dt.timedelta(k)
            P = []
            for m in modeles:
                f = F[n, m, k]
                # la prévision la plus récente est dans la série d'échéance 0 ; la correction vient de l'échéance k
                brut = F[n, m, 0].get(d, (None, None))
                c = [correction({j: v for j, v in f.items() if j < auj}, X[n], i) for i in (0, 1)]
                P.append(tuple(None if brut[i] is None or c[i] is None else round(brut[i] + c[i], 1) for i in (0, 1)))
            for i, sens in ((1, "chaud"), (0, "froid")):
                V = [p[i] for p in P if p[i] is not None]
                if len(V) < 2:
                    continue
                complets += 1

                def test(v):
                    copie = {a: list(b) for a, b in ref.items()}
                    r = [e for e in examiner(copie, d, *((v, None) if i == 0 else (None, v))) if e[5]]
                    return r[0] if r else None
                T = [t for t in (test(round(v + (marge if i == 0 else -marge), 1)) for v in V) if t]
                if marge and len(T) < 3:
                    continue
                if T:
                    med = round(statistics.median(V), 1)
                    t = test(med) or max(T, key=lambda e: ORDRE[e[1]])
                    A.append(dict(date=d, station=n, sens=sens, niveau=t[1], accord=len(T), modeles=len(V), avance=k, prevu=med,
                                  mini=min(V), maxi=max(V), record=t[3], date_record=dt.date.fromisoformat(t[4])))
    A.sort(key=lambda a: (a["date"], -a["accord"], ORDRE[a["niveau"]]))
    return A, complets


def rubrique(A, auj, maintenant):
    md = [f"## Records possibles d'ici au {date_fr(auj + dt.timedelta(5))}", ""]
    forts = [a for a in A if a["accord"] >= 2]
    if forts:
        md += ["| Jour | Station | Chance | Record visé | Prévu (fourchette) | Record à battre |", "|---|---|---|---|---|---|"]
        for a in forts:
            md.append(f"| {JOURS[a['date'].weekday()].capitalize()} {a['date'].day} | **{a['station']}** | {NIVEAUX[a['accord']] if a['avance'] < 4 else '🟪 Tendance'} | "
                      f"{'🔴 Chaud' if a['sens'] == 'chaud' else '🔵 Froid'} – {periode(a['niveau'], a['date'])} | "
                      f"**{nb(a['prevu'])} °C** ({nb(a['mini'])} à {nb(a['maxi'])}) | {nb(a['record'])} °C, {date_fr(a['date_record'])} |")
    else:
        md.append("**Aucun record en vue dans les 50 stations.**")
    faibles = [a for a in A if a["accord"] == 1]
    if faibles:
        md += ["", f"{NIVEAUX[1]} (un seul modèle) : " + ", ".join(
            f"{a['station']} {JOURS[a['date'].weekday()]} {a['date'].day} ({'chaud' if a['sens'] == 'chaud' else 'froid'})" for a in faibles) + "."]
    md += ["", "Trois modèles comparés, corrigés de leur écart habituel dans chaque station : " + ", ".join(MODELES.values()) + ". "
           "Probable : les trois annoncent un record. Possible : deux sur trois. "
           "Tendance, à 4 et 5 jours : les modèles " + ", ".join(LOINTAINS.values()) + " dépassent tous le record d'au moins 1 °C. "
           f"Prévisions : [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Calculé le {date_fr(maintenant.date())} à {maintenant:%H h %M} UTC."]
    return md


def main():
    maintenant = dt.datetime.now(dt.timezone.utc)
    auj = maintenant.date()
    noms = [s["station"] for s in stations()]
    socle = json.load(open("donnees/records_1945-2024.json", encoding="utf-8"))
    X = avec_direct(charger(), auj)
    A, complets = analyser(telecharger(MODELES, (0, 1, 2, 3)), X, socle, noms, auj)
    try:
        L, n = analyser(telecharger(LOINTAINS, (4, 5)), X, socle, noms, auj, LOINTAINS, (4, 5), MARGE)
        print(f"À 4 et 5 jours : {n} prévisions exploitables sur {len(noms) * 4}, {len(L)} tendance(s)")
        A += L
    except requests.RequestException:
        print("Prévisions à 4 et 5 jours indisponibles")
    print(f"{complets} prévisions exploitables sur {len(noms) * 8}, {len(A)} alerte(s)")
    if complets < len(noms) * 8 * .8:
        raise SystemExit("Prévisions trop incomplètes : rien n'est publié")
    champs = ["calcul", "date", "station", "sens", "niveau", "accord", "modeles", "avance", "prevu", "mini", "maxi", "record", "date_record", "alerte"]
    L = [{**a, "calcul": f"{maintenant:%Y-%m-%dT%H:%M}Z", "alerte": "oui" if a["accord"] == 3 else "non"} for a in A]
    for chemin, mode in ((SORTIE, "w"), (HISTO, "a")):
        neuf = mode == "w" or not os.path.exists(chemin)
        with open(chemin, mode, newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, champs)
            if neuf:
                w.writeheader()
            w.writerows(L)
    t = open("README.md", encoding="utf-8").read()
    a, b = t.index(DEB), t.index(FIN)
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(t[:a] + DEB + "\n" + "\n".join(rubrique(A, auj, maintenant)) + "\n\n" + t[b:])


if __name__ == "__main__":
    main()
