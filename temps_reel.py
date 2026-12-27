"""En direct : maximum et minimum provisoires des 50 stations (API Météo-France), comparés aux records."""
import csv
import datetime as dt
import io
import json
import os
import sys
import time
from zoneinfo import ZoneInfo

import requests

from commun import examiner, stations
from records import ORDRE, charger, date_fr, nb, periode

B = "https://public-api.meteofrance.fr/public/DPPaquetObs/v2/paquet/"
DIRECT = "donnees/direct.csv"
DEB, FIN = "<!-- DIRECT -->", "<!-- /DIRECT -->"
UTC, H1, J1 = dt.timezone.utc, dt.timedelta(hours=1), dt.timedelta(days=1)


def appel(chemin, **p):
    for essai in range(4):
        try:
            r = requests.get(B + chemin, params={**p, "format": "csv"}, timeout=60, headers={"apikey": os.environ["METEOFRANCE_CLE"].strip()})
        except requests.RequestException as e:
            r, erreur = None, type(e).__name__
            time.sleep(20)
            continue
        erreur = r.status_code
        if r.status_code in (401, 403):
            raise SystemExit("Clé Météo-France refusée : elle est peut-être expirée")
        if r.ok:
            return list(csv.DictReader(io.StringIO(r.text), delimiter=";"))
        if r.status_code < 500 and r.status_code != 429:
            break
        time.sleep(20)
    print(f"{chemin} {p} : erreur {erreur}")
    return []


def celsius(t):
    v = round(float(t) - 273.15, 1) if t else None
    return v if v is not None and -45 <= v <= 50 else None


def heure(t):
    return dt.datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def telecharger(S, maintenant):
    """{station: {fin de l'heure: [mini, maxi]}} : mesures horaires sur 4 jours, puis mesures toutes les 6 minutes."""
    nom = {s["poste_suivant"] or s["poste"]: s["station"] for s in S}
    M = {n: {} for n in nom.values()}
    for dep in sorted({s["departement"] for s in S}):
        for l in appel("horaire", **{"id-departement": dep.lstrip("0")}):
            n = nom.get(l["geo_id_insee"])
            if not n:
                continue
            t, tn, tx = (celsius(l[c]) for c in ("t", "tn", "tx"))
            # un extrême très éloigné de la température de la même heure est une erreur de mesure
            if t is not None:
                tn, tx = (None if v is not None and abs(v - t) > 15 else v for v in (tn, tx))
            M[n][heure(l["validity_time"])] = [tn, tx]
    if not any(M.values()):
        raise SystemExit("Météo-France ne répond pas : rien n'est publié")
    derniere = max(max(v) for v in M.values() if v)
    q = derniere + dt.timedelta(minutes=6)
    while q < maintenant - dt.timedelta(minutes=5):
        for l in appel("stations/infrahoraire-6m", date=q.strftime("%Y-%m-%dT%H:%M:%SZ")):
            n, v = nom.get(l["geo_id_insee"]), celsius(l["t"])
            if n and v is not None:
                d = heure(l["validity_time"])
                h = d.replace(minute=0) + (H1 if d.minute else 0 * H1)
                a, b = M[n].get(h, [None, None])
                M[n][h] = [v if a is None else min(a, v), v if b is None else max(b, v)]
        q += dt.timedelta(minutes=6)
    return M


def jour(m, d):
    """(tn, tx, heures présentes) : Tn de 18 h la veille à 18 h, Tx de 6 h à 6 h le lendemain (UTC), comme Météo-France."""
    z = dt.datetime(d.year, d.month, d.day, tzinfo=UTC)
    N = [m[z + k * H1][0] for k in range(-5, 19) if z + k * H1 in m]
    X = [m[z + k * H1][1] for k in range(7, 31) if z + k * H1 in m]
    N, X = [v for v in N if v is not None], [v for v in X if v is not None]
    return min(N) if N else None, max(X) if X else None, len(N), len(X)


def main():
    maintenant = dt.datetime.now(UTC)
    auj, S = maintenant.date(), stations()
    M, X = telecharger(S, maintenant), charger()
    socle = json.load(open("donnees/records_1945-2024.json", encoding="utf-8"))
    if "--controle" in sys.argv:
        controle(M, X, auj)
    lignes, R, proches, muettes, partielles = [], [], [], [], []
    for i, s in enumerate(S):
        n = s["station"]
        ref = {k: list(v) for k, v in socle[n]["records"].items()}
        for d in sorted(X[n]):
            examiner(ref, d, *X[n][d])
        if not M[n] or max(M[n]) < maintenant - 4 * H1:
            muettes.append(n)
        elif sum(h > maintenant - J1 for h in M[n]) < 21:
            partielles.append(n)
        for d in [auj - k * J1 for k in (2, 1, 0)]:
            if d in X[n]:
                continue
            tn, tx, hn, hx = jour(M[n], d)
            if tn is None and tx is None:
                continue
            lignes.append([n, d, *("" if v is None else f"{v:.1f}" for v in (tn, tx)), hn, hx])
            avant = {k: list(v) for k, v in ref.items()}
            E = examiner(ref, d, tn, tx)
            R += [(d, ORDRE[e[1]], i, n, *e) for e in E]
            if d == auj:
                for sens, v, sg in (("chaud", tx, 1), ("froid", tn, -1)):
                    if v is None or any(e[0] == sens for e in E):
                        continue
                    e = [e for e in examiner(avant, d, *((None, round(v + 1, 1)) if sg == 1 else (round(v - 1, 1), None)))]
                    if e:
                        proches.append(f"{n} ({nb(v)} °C, record {nb(e[0][3])} °C)")
    with open(DIRECT, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["station", "date", "tn_provisoire", "tx_provisoire", "heures_tn", "heures_tx"]] + lignes)
    R.sort(key=lambda r: (-r[0].toordinal(), not r[9], r[1], r[2]))
    with open("donnees/records_direct.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["date", "station", "sens", "niveau", "valeur", "record", "date_record", "battu"]] +
                                [[d, n, sens, niveau, v, av, ad, "oui" if battu else "non"] for d, _, _, n, sens, niveau, v, av, ad, battu in R])
    print(f"{len(S) - len(muettes)} stations en direct, {len(R)} record(s) provisoire(s), {len(proches)} proche(s), sans mesure : {muettes}, partielles : {partielles}")
    if len(muettes) > len(S) / 2:
        raise SystemExit("Trop de stations sans mesure : rien n'est publié")

    paris = maintenant.astimezone(ZoneInfo("Europe/Paris"))
    md = [f"## En direct : {date_fr(paris.date())}, {paris:%H h %M} (heure de Paris)", ""]
    if R:
        md += ["| Jour | Station | Record | Valeur provisoire | Ancien record |", "|---|---|---|---|---|"]
        for d, _, _, n, sens, niveau, v, av, ad, battu in R:
            md.append(f"| {date_fr(d)} | **{n}** | {'🔴 Chaud' if sens == 'chaud' else '🔵 Froid'} – {periode(niveau, d)}{'' if battu else ', égalé'} | "
                      f"**{nb(v)} °C** | {nb(av)} °C, {date_fr(dt.date.fromisoformat(ad))} |")
    else:
        premier = min((r[1] for r in lignes), default=auj)
        md.append(f"**Aucun record battu ni égalé depuis le {date_fr(premier)}.**")
    if proches:
        md += ["", "À 1 °C ou moins d'un record aujourd'hui : " + ", ".join(proches) + "."]
    if muettes:
        md += ["", f"Sans mesure récente : {', '.join(muettes)}."]
    if partielles:
        md += ["", f"Mesures incomplètes ces dernières 24 heures : {', '.join(partielles)}."]
    md += ["", "Mesures provisoires de Météo-France, avant contrôle. Le maximum d'un jour peut encore changer jusqu'au lendemain matin."]
    t = open("README.md", encoding="utf-8").read()
    a, b = t.index(DEB), t.index(FIN)
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(t[:a] + DEB + "\n" + "\n".join(md) + "\n\n" + t[b:])


def controle(M, X, auj):
    """Écart entre le calcul en direct et la valeur quotidienne officielle."""
    for d in [auj - k * J1 for k in (4, 3, 2)]:
        for i, c in ((0, "Tn"), (1, "Tx")):
            E = []
            for n in M:
                j = jour(M[n], d)
                if j[2 + i] == 24 and d in X[n] and X[n][d][i] is not None:
                    E.append((round(j[i] - X[n][d][i], 1), n))
            if E:
                print(f"CONTROLE {d} {c} : {len(E)} stations, identiques {sum(e == 0 for e, _ in E)}, écarts", [x for x in E if x[0]][:12])


if __name__ == "__main__":
    main()
