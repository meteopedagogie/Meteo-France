"""Chaque jour : records décadaires, mensuels et absolus battus dans les 50 stations."""
import csv
import datetime as dt
import json
import os

from carte import carte

from commun import adresses, examiner, lire, serie, stations

RECENT, JOURNAL = "donnees/temperatures_depuis_2025.csv", "donnees/journal_records.csv"
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
ORDRE = {"absolu": 0, "mensuel": 1, "décadaire": 2}


def date_fr(d):
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def nb(x):
    return f"{x:.1f}".replace(".", ",").replace("-", "−")


def periode(niveau, d):
    if niveau == "absolu":
        return "Absolu"
    if niveau == "mensuel":
        return f"Mensuel ({MOIS[d.month - 1]})"
    return "Décadaire (" + ("1er-10", "11-20", "21-fin")[min((d.day - 1) // 10, 2)] + f" {MOIS[d.month - 1]})"


def garde(nom):
    """Rubrique écrite par un autre programme : conservée telle quelle en attendant sa prochaine mise à jour."""
    a, b = f"<!-- {nom} -->", f"<!-- /{nom} -->"
    t = open("README.md", encoding="utf-8").read() if os.path.exists("README.md") else ""
    return t[t.index(a):t.index(b) + len(b)] if a in t and b in t else a + "\n" + b


def charger():
    X = {}
    if os.path.exists(RECENT):
        f_ = lambda t: float(t) if t else None
        with open(RECENT, encoding="utf-8") as f:
            for l in csv.DictReader(f):
                X.setdefault(l["station"], {})[dt.date.fromisoformat(l["date"])] = (f_(l["tn"]), f_(l["tx"]))
    return X


def main():
    S = stations()
    X, echecs = charger(), []
    urls = adresses("latest")
    for dep in sorted({s["departement"] for s in S}):
        ici = [s for s in S if s["departement"] == dep]
        postes = {p for s in ici for p in (s["poste"], s["poste_suivant"]) if p}
        try:
            tout = {p: {} for p in postes}
            for u in sorted(urls[dep]):
                for p, v in lire(u, postes).items():
                    tout[p].update(v)
        except Exception as e:
            echecs.append(dep)
            print(f"Département {dep} : échec ({e})")
            continue
        for s in ici:
            X.setdefault(s["station"], {}).update(
                {d: v for d, v in serie(s, tout).items() if d >= dt.date(2025, 1, 1) and v != (None, None)})
    noms = [s["station"] for s in S]
    with open(RECENT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["station", "date", "tn", "tx"])
        for n in noms:
            for d in sorted(X.get(n, {})):
                w.writerow([n, d] + ["" if v is None else f"{v:.1f}" for v in X[n][d]])

    socle = json.load(open("donnees/records_1945-2024.json", encoding="utf-8"))
    J = []
    for n in noms:
        ref = {k: list(v) for k, v in socle[n]["records"].items()}
        for d in sorted(X.get(n, {})):
            for sens, niveau, v, av, ad, battu in examiner(ref, d, *X[n][d]):
                J.append((d, ORDRE[niveau], noms.index(n), n, sens, niveau, v, av, dt.date.fromisoformat(ad), battu))
    J.sort(key=lambda r: (-r[0].toordinal(), not r[9], r[1], r[2]))
    with open(JOURNAL, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["date", "station", "sens", "niveau", "periode", "valeur", "ancien_record", "date_ancien_record", "battu_ou_egale"])
        for d, _, _, n, sens, niveau, v, av, ad, battu in J:
            w.writerow([d, n, sens, niveau, periode(niveau, d), f"{v:.1f}".replace(".", ","),
                        f"{av:.1f}".replace(".", ","), ad, "battu" if battu else "égalé"])

    dernier = max(max(x) for x in X.values() if x)
    manquantes = [n for n in noms if dernier not in X.get(n, {})]

    def tableau(L, avec_date=False):
        t = ["| " + ("Date | " if avec_date else "") + "Station | Record | Valeur | Ancien record |",
             "|" + "---|" * (5 if avec_date else 4)]
        for d, _, _, n, sens, niveau, v, av, ad, battu in L:
            t.append("| " + (f"{date_fr(d)} | " if avec_date else "") + f"**{n}** | {'🔴 Chaud' if sens == 'chaud' else '🔵 Froid'} – "
                     f"{periode(niveau, d)}{'' if battu else ', égalé'} | **{nb(v)} °C** | {nb(av)} °C, {date_fr(ad)} |")
        return t

    md = ["# Records de température en France – 50 stations", "",
          garde("DIRECT"), "",
          garde("PREVISIONS"), "",
          f"## Dernier jour connu : {date_fr(dernier)[0].upper() + date_fr(dernier)[1:]}", ""]
    jour = [r for r in J if r[0] == dernier]
    md += tableau(jour) if jour else ["**Aucun record battu ni égalé ce jour-là.**"]
    if manquantes:
        md += ["", f"Pas encore de données pour : {', '.join(manquantes)}."]
    os.makedirs("images", exist_ok=True)
    carte(dernier, date_fr)
    md += ["", f"![Carte des records {dernier.year}](images/carte_records_{dernier.year}.png)"]
    avant = [r for r in J if r[0] < dernier][:20]
    md += ["", "## Les 20 records précédents", ""]
    md += tableau(avant, True) if avant else ["Aucun."]
    md += ["", "## Bilan par année (records battus)", "",
           "| Année | Chaud : absolus | mensuels | décadaires | Froid : absolus | mensuels | décadaires |", "|" + "---|" * 7]
    for a in sorted({r[0].year for r in J}, reverse=True):
        c = lambda s, n: sum(r[0].year == a and r[4] == s and r[5] == n and r[9] for r in J)
        md.append(f"| {a} | " + " | ".join(str(c(s, n)) for s in ("chaud", "froid") for n in ORDRE) + " |")
    md += ["", "## Lecture", "",
           "- **Chaud** : température maximale la plus haute. **Froid** : température minimale la plus basse.",
           "- Seul le niveau le plus élevé est cité : un record absolu est aussi mensuel et décadaire.",
           "- Records depuis 1945, ou depuis l'ouverture de la station si elle est plus récente. "
           "Les données récentes peuvent encore être corrigées par Météo-France.",
           "- Reims et Gourdon sont des séries enchaînées de deux postes voisins.",
           "- Fond de carte : départements, france-geojson (IGN, Insee). Police : Inter (licence OFL).",
           "- Tous les records depuis 2025 : [`donnees/journal_records.csv`](donnees/journal_records.csv).", "",
           "**Source : https://meteo.data.gouv.fr/ (Météo-France)**  ", "**Réalisation : @MeteoPedagogie** <img src='logo/logo-meteo-pedagogie.png' alt='Logo Météo Pédagogie' height='28' align='absmiddle'>", ""]
    open("README.md", "w", encoding="utf-8").write("\n".join(md))
    print(f"Dernier jour {dernier} : {len(jour)} record(s), {len(manquantes)} station(s) manquante(s), {len(J)} au journal")
    if echecs:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
