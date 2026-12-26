"""Lecture des fichiers quotidiens de Météo-France et calcul des records."""
import csv
import datetime as dt
import gzip
import io
import re
import time

import requests

DEBUT = dt.date(1945, 1, 1)   # les valeurs antérieures ne sont pas utilisées
API = "https://www.data.gouv.fr/api/1/datasets/donnees-climatologiques-de-base-quotidiennes/"
session = requests.Session()
session.headers["User-Agent"] = "stations-france (MeteoPedagogie)"


def get(url, essais=4):
    for i in range(essais):
        try:
            r = session.get(url, timeout=180)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == essais - 1:
                raise
            time.sleep(5 * 2 ** i)


def stations():
    with open("stations.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def adresses(motif):
    """{département: [url...]} pour les fichiers « RR-T-Vent » dont le nom contient motif."""
    res = {}
    for r in get(API).json()["resources"]:
        m = re.search(r"/Q_(\w\w)_" + motif + r"[^/]*RR-T-Vent\.csv\.gz$", r["url"])
        if m:
            res.setdefault(m[1], []).append(r["url"])
    return res


def valeur(texte, qualite):
    """Température, ou None si absente, douteuse (code 2) ou impossible."""
    if not texte.strip() or qualite.strip() == "2":
        return None
    v = float(texte)
    return v if -45 <= v <= 50 else None


def lire(url, postes):
    """{poste: {date: (tn, tx)}}"""
    res = {p: {} for p in postes}
    with gzip.open(io.BytesIO(get(url).content), "rt", encoding="utf-8", errors="replace") as f:
        for l in csv.DictReader(f, delimiter=";"):
            p = l["NUM_POSTE"].strip().zfill(8)
            if p in res:
                d = dt.datetime.strptime(l["AAAAMMJJ"], "%Y%m%d").date()
                if d >= DEBUT:
                    res[p][d] = (valeur(l["TN"], l["QTN"]), valeur(l["TX"], l["QTX"]))
    return res


def serie(s, par_poste):
    """Série d'une station, en enchaînant les deux postes s'il y en a deux."""
    a = par_poste.get(s["poste"], {})
    if not s["poste_suivant"]:
        return dict(a)
    fin = dt.date.fromisoformat(s["dernier_jour_poste"])
    res = {d: v for d, v in par_poste.get(s["poste_suivant"], {}).items() if d > fin or d not in a}
    res.update({d: v for d, v in a.items() if d <= fin})
    return res


def decade(d):
    return min((d.day - 1) // 10, 2) + 1


def cles(d):
    """Du plus important au moins important."""
    return (("absolu", "a"), ("mensuel", f"m{d.month}"), ("décadaire", f"d{d.month}-{decade(d)}"))


def examiner(ref, d, tn, tx):
    """Compare un jour aux records, puis met les records à jour.
    Renvoie [(sens, niveau, valeur, ancienne valeur, ancienne date, battu ?)], niveau le plus élevé seulement."""
    res = []
    for sens, v, signe in (("chaud", tx, 1), ("froid", tn, -1)):
        if v is None:
            continue
        trouve = None
        for niveau, c in cles(d):
            k = f"{sens}/{c}"
            ancien = ref.get(k)
            if ancien is None:
                ref[k] = [v, d.isoformat()]
                continue
            ecart = round((v - ancien[0]) * signe, 1)
            if ecart >= 0 and (trouve is None or (ecart > 0 and not trouve[5])):
                trouve = (sens, niveau, v, ancien[0], ancien[1], ecart > 0)
            if ecart > 0:
                ref[k] = [v, d.isoformat()]
        if trouve:
            res.append(trouve)
    return res
