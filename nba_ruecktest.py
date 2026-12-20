"""Einmaliger NBA-Rücktest. Aus dem Repo mit vollständigem Git-Verlauf ausführen."""
import csv
import json
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
import nba
import matchup

VORHER = "ff44d8caf9fe1fc212a2184217af58a28559098b"
NACHHER = "3269a3f734603de4dab4b86ea9f47d8f1c9bae29"
URL = ("https://raw.githubusercontent.com/xtheredshirtx/fanduel-player-data/"
       "3c5cc4e9ec1e48986da2c8e18c230840cc96d05a/NBA/csv/"
       "NBA_players_game_log_2026-27_as_of_2026-12-18.csv")


def archiv(commit):
    return json.loads(subprocess.check_output(["git","show",commit+":data/nba.json"]))


def key(t):
    return t["spiel"], t["id"], t["markt"], t["linie"]


def rechnen(h, csv_text):
    bericht = h["einsatz"]
    zeit = datetime.fromisoformat(bericht["geprueft"])
    daten = {}
    for r in csv.DictReader(csv_text.splitlines()):
        if r["Date"] <= "2026-12-17" and float(r["Minutes"]) > 0:
            daten[r["ID"],r["Date"]] = [r["Player"], r["Team"], r["Opp"].strip("@ "),
                *[int(r[k]) for k in ("Points","Rebounds","Assists","Steals","Blocks")],
                float(r["Minutes"]), *[int(r[k] or 0) for k in ("FGA","3PA","FTA","Off Reb","Turnovers")],
                r["Pos"],int(r["3PM"]),int(r["FTM"])]
    personen = nba.gruppen(daten)
    rollen = nba.rollenvergleich(personen)
    profile = matchup.profile(personen)
    for pid,p in h["spieler"].items():
        for r in p["tage"]:
            quelle = daten.get((pid,r[0]))
            r.extend(quelle[8:] if quelle and quelle[1:3]==r[1:3] else [0])
    ergebnis = []
    for t in h["tipps"]:
        start = datetime.fromisoformat(t["zeit"])
        if start<=zeit or datetime.fromisoformat(t["stand"])>=start:
            continue
        pid = t["id"]
        if pid in bericht["status"]:
            continue
        assert h["stand"] < str(start.astimezone(nba.OST).date())
        m = nba.schaetzung(t,h["spieler"][pid],rollen.get(pid,{}),bericht["status"])
        if not m:
            continue
        t["modell"] = m
        t["statistisch"] = sum(t["serie"][:10])>=7 and t["abstand"]>=10
        t["auffaellig"] = sum(t["serie"][:10])>=7 and m["abstand"]>=10
        t["matchup"] = matchup.prognose(t,h["spieler"][pid],rollen.get(pid,{}),profile)
        assert "wert" not in t
        ergebnis.append(t)
    return ergebnis


def main():
    tipps = rechnen(archiv(VORHER), nba.abruf(URL))
    # Ergebnisse erst nach Berechnung aller vier Vorhersagen lesen.
    resultate = {key(t):t["wert"] for t in archiv(NACHHER)["tipps"] if "wert" in t}
    fertig = [dict(t,wert=resultate[key(t)]) for t in tipps if key(t) in resultate]
    print(len(tipps),len(fertig),Counter(t["zeit"] for t in fertig))
    assert len({key(t) for t in fertig}) == len(fertig)
    Path("data/nba-ruecktest.json").write_text(json.dumps(fertig,ensure_ascii=False,separators=(",",":")),encoding="utf8")


if __name__=="__main__":
    main()
