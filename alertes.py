"""Ouvre un ticket GitHub (e-mail et notification sur le téléphone) quand un record tombe ou devient probable. Une seule alerte par événement."""
import csv
import datetime as dt
import json
import os
import sys

import requests

from records import ORDRE, date_fr, nb, periode

ETAT = "donnees/alertes_envoyees.json"
DEPOT, PROPRIO = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_REPOSITORY_OWNER", "")
JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()


def lire(chemin):
    if not os.path.exists(chemin):
        return []
    with open(chemin, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def nouveaux(L, famille, etat, auj):
    """Événements jamais signalés, ou dont le niveau a monté depuis (décadaire, puis mensuel, puis absolu)."""
    res = []
    for l in L:
        cle = f"{famille}|{l['date']}|{l['station']}|{l['sens']}"
        if cle not in etat or ORDRE[l["niveau"]] < ORDRE[etat[cle]]:
            etat[cle] = l["niveau"]
            res.append(l)
    return sorted(res, key=lambda l: (ORDRE[l["niveau"]], l["date"]))


def jour(l):
    d = dt.date.fromisoformat(l["date"])
    return f"{JOURS[d.weekday()]} {date_fr(d)}"


def ligne(l, champ):
    d = dt.date.fromisoformat(l["date"])
    f = f" ({nb(float(l['mini']))} à {nb(float(l['maxi']))} °C)" if "mini" in l else ""
    return (f"- **{l['station']}**, {jour(l)} : **{nb(float(l[champ]))} °C**{f}. Record {'de chaleur' if l['sens'] == 'chaud' else 'de froid'} "
            f"{periode(l['niveau'], d).lower()}, à battre : {nb(float(l['record']))} °C, {date_fr(dt.date.fromisoformat(l['date_record']))}.")


def titre(R, P):
    L, champ = (R, "valeur") if R else (P, "prevu")
    a = L[0]
    t = f"{'🔴' if a['sens'] == 'chaud' else '🔵'} " + ("Record battu" if R else "Record en vue") + f" : {a['station']} {nb(float(a[champ]))} °C"
    if P and not R:
        t += f" {JOURS[dt.date.fromisoformat(a['date']).weekday()]}"
    t += f" ({a['niveau']})"
    n = len(R) + len(P) - 1
    return t + (f" et {n} autre{'s' if n > 1 else ''}" if n else "")


def corps(R, P):
    md = [f"@{PROPRIO}", ""]
    if R:
        md += ["### Records battus (valeurs provisoires)", ""] + [ligne(l, "valeur") for l in R] + [""]
    if P:
        md += ["### Records en vue", ""] + [ligne(l, "prevu") for l in P] + [""]
    return "\n".join(md + [f"[Voir la page](https://github.com/{DEPOT})"])


def envoyer(titre_, corps_):
    r = requests.post(f"https://api.github.com/repos/{DEPOT}/issues", timeout=60, json={"title": titre_, "body": corps_, "assignees": [PROPRIO]},
                      headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    print("Alerte envoyée :", titre_, r.json()["html_url"])


def main():
    if "--essai" in sys.argv:
        return envoyer("🔔 Essai d'alerte : tout fonctionne", f"@{PROPRIO}\n\nCeci est un essai, aucun record n'est tombé. Vous recevrez un message comme celui-ci "
                       f"quand un record tombera ou deviendra probable.\n\n[Voir la page](https://github.com/{DEPOT})")
    auj = dt.datetime.now(dt.timezone.utc).date()
    etat = json.load(open(ETAT, encoding="utf-8")) if os.path.exists(ETAT) else {}
    etat = {k: v for k, v in etat.items() if k.split("|")[1] >= str(auj - dt.timedelta(10))}
    R = nouveaux([l for l in lire("donnees/records_direct.csv") if l["battu"] == "oui" and l["date"] >= str(auj - dt.timedelta(1))], "record", etat, auj)
    P = nouveaux([l for l in lire("donnees/previsions_records.csv") if l["alerte"] == "oui" and l["date"] >= str(auj)
                  and f"record|{l['date']}|{l['station']}|{l['sens']}" not in etat], "prevision", etat, auj)
    if R or P:
        envoyer(titre(R, P), corps(R, P))
    else:
        print("Aucune nouvelle alerte")
    with open(ETAT, "w", encoding="utf-8") as f:
        json.dump(etat, f, ensure_ascii=False, indent=0, sort_keys=True)


if __name__ == "__main__":
    main()
