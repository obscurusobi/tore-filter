"""NBA-Rücktest aus getrennten Vorabständen. Aus dem Repo mit vollständigem Git-Verlauf ausführen."""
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


def spiellog(csv_text, bis):
    daten = {}
    for r in csv.DictReader(csv_text.splitlines()):
        if r["Date"] <= bis and float(r["Minutes"]) > 0:
            daten[r["ID"],r["Date"]] = [r["Player"], r["Team"], r["Opp"].strip("@ "),
                *[int(r[k]) for k in ("Points","Rebounds","Assists","Steals","Blocks")],
                float(r["Minutes"]), *[int(r[k] or 0) for k in ("FGA","3PA","FTA","Off Reb","Turnovers")],
                r["Pos"],int(r["3PM"]),int(r["FTM"])]
    return daten


def rechnen(h, csv_text, tag):
    bericht = h["einsatz"]
    zeit = datetime.fromisoformat(bericht["geprueft"])
    daten = spiellog(csv_text, h["stand"])
    personen = nba.gruppen(daten)
    rollen = nba.rollenvergleich(personen)
    profile = matchup.profile(personen)
    for pid,p in h["spieler"].items():
        for r in p["tage"]:
            quelle = daten.get((pid,r[0]))
            r[8:] = quelle[8:] if quelle and quelle[1:3]==r[1:3] else [0]
    ergebnis = []
    for t in h["tipps"]:
        start = datetime.fromisoformat(t["zeit"])
        if str(start.astimezone(nba.OST).date()) != tag:
            continue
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
        if t["matchup"]:
            ergebnis.append(t)
    return ergebnis


def csv_archiv(commit, datum):
    return nba.abruf("https://raw.githubusercontent.com/xtheredshirtx/fanduel-player-data/"
                     f"{commit}/NBA/csv/NBA_players_game_log_2026-27_as_of_{datum}.csv")


def main():
    h = archiv("ae9c15ed3eec5e2908e16a30aaf71561250a307f")
    # Manuell übertragene Ausfälle für ATL@DEN, nur damals bekannte Kader.
    # https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_08_30PM.pdf
    aus = {"ATL": {"Rafael Castro", "Mouhamed Gueye", "Jalen Johnson", "CJ McCollum",
                   "Asa Newell", "Henri Veesaar"},
           "DEN": {"Kris Dunn", "Rui Hachimura", "Derrick Jones Jr.", "Spencer Jones", "Cam Whitmore"}}
    assert all(t["teams"] == ["ATL", "DEN"] for t in h["tipps"])
    h["einsatz"] = dict(geprueft="2026-12-17T20:30:00-05:00",
        status={pid: ["aus", "2026-12-17"] for pid,p in h["spieler"].items()
                if p["name"] in aus.get(p["team"], set())})
    log16 = csv_archiv("1534a59a328158a9c3eef015262a3f4e0e8f6e78", "2026-12-16")
    tipps = rechnen(h, log16, "2026-12-17")
    tipps += rechnen(archiv(VORHER), nba.abruf(URL), "2026-12-18")
    log19 = csv_archiv("b792c42814836036cf1ec2a6915c8de4493f7133", "2026-12-19")
    # Je Partie den letzten verfügbaren Bericht vor Beginn verwenden.
    spaet = archiv("dc1399115769022bde8299f4a0ea6ec5d8b13f13")
    letzte = {key(t):t for t in rechnen(archiv(NACHHER), log19, "2026-12-19")
              if datetime.fromisoformat(t["zeit"]) <= datetime.fromisoformat(spaet["einsatz"]["geprueft"])}
    letzte.update({key(t):t for t in rechnen(spaet, log19, "2026-12-19")})
    tipps.extend(letzte.values())

    # Erst jetzt die Resultate anfügen.
    resultate = {key(t):t["wert"] for t in archiv(NACHHER)["tipps"] if "wert" in t}
    log20 = csv_archiv("a736cbeee75084c5381e38da8c72cfdcc526ae77", "2026-12-20")
    nba.auswerten(list(letzte.values()), nba.gruppen(spiellog(log20, "2026-12-19")),
                  datetime.fromisoformat("2026-12-20T17:44:21+00:00"))
    fertig = [dict(t,wert=resultate[key(t)]) if key(t) in resultate else t
              for t in tipps if key(t) in resultate or "wert" in t]
    print(len(tipps),len(fertig),Counter(t["zeit"] for t in fertig))
    assert len({key(t) for t in fertig}) == len(fertig)
    assert len({t["spiel"] for t in fertig}) == 12
    Path("data/nba-ruecktest.json").write_text(json.dumps(fertig,ensure_ascii=False,separators=(",",":")),encoding="utf8")


if __name__=="__main__":
    main()
