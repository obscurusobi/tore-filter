"""Einmaliger Über-Punkte-Rücktest. Manuell mit python gold_archiv.py erstellen."""

import gzip
import zipfile
import xml.etree.ElementTree as ET
import csv, json, tempfile, urllib.request
from pathlib import Path

C = Path(tempfile.gettempdir()) / "profilc_archiv_2526"
C.mkdir(exist_ok=True)


def get(url, name):
    p = C / name
    if not p.exists():
        p.write_bytes(
            urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                timeout=30,
            ).read()
        )
    return p


def erstellen(zonen=False):
    root = "https://raw.githubusercontent.com/"
    csvlink = "xtheredshirtx/fanduel-player-data/42c9c8c7898410c4bb7d3dd4fe4b188cde885491/NBA/csv/NBA_players_game_log_2025-26_as_of_2026-12-21.csv"
    log = get(root + csvlink, "log.csv").read_text(encoding="utf8")
    import nba, nba_ruecktest as r, nba_kalibrierung as k, matchup
    from datetime import datetime, timedelta
    from collections import defaultdict, Counter

    if zonen:
        import wurfzonen as w
        def csv_datei(pfad):
            return get(w.QUELLE + pfad, pfad.split("/")[-1]).read_text(encoding="utf8")
        saison = w.Saison(w.laden(csv_datei("nba_stats_player_game_logs/player_game_logs_2026.csv"),
                                  csv_datei("nba_shot_lineups/shot_lineups_2026.csv"),
                                  csv_datei("nba_game_stints/nba_game_stints_2026.csv")))
        import offensive
        test, simulation, volumen = {}, {}, {}
    daten = r.spiellog(log, "2026-06-30")
    d = datetime.fromisoformat
    preise = defaultdict(list)
    f = get(
        root
        + "iamwerewolf1007/PropEdgeV12.0/1ccff1437328ec4d9d824ddb14b7477e3f2618a5/source-files/PropEdge_-_Match_and_Player_Prop_lines_.xlsx",
        "archiv.xlsx",
    )
    # Dieses fest versionierte Blatt enthält Inline-Text und Excel-Datumszahlen.
    with zipfile.ZipFile(f) as buch:
        zeilen = ET.fromstring(buch.read("xl/worksheets/sheet1.xml")).find("{*}sheetData")
        kopf = ["".join(z.itertext()) for z in zeilen[0]]
        a = []
        for zeile in zeilen[1:]:
            felder = {kopf[ord(z.get("r")[0])-65]: "".join(z.itertext()) for z in zeile}
            felder["Date"] = (datetime(1899, 12, 30) + timedelta(days=int(felder["Date"]))).date().isoformat()
            a.append(felder)
    tage = {x["Date"] for x in a if x["Date"] >= "2025-11-24"}
    del zeilen

    archive = "karllennon/NBA-Outcome-Predictor"
    sha = "a5e752ee101cc3f02694966c9c91ade290c74926"
    z = zipfile.ZipFile(
        get("https://codeload.github.com/" + archive + "/zip/" + sha, "reports.zip")
    )
    files = [f for f in z.namelist() if "/injury_reports/" in f and f.endswith("csv.gz")]
    berichte = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))

    for file in files:
        tag = file.split("/")[-1][:10]
        if tag not in tage:
            continue
        for row in csv.DictReader(
            gzip.decompress(z.read(file)).decode("utf-8-sig").splitlines()
        ):
            if row["GAME_DATE"] != tag:
                continue

            team = nba.TEAMS.get(row["TEAM_NAME"].split()[-1])
            if not team or not row["PLAYER"] or not row["STATUS"]:
                continue
            zeit = d(row["REPORT_TIME"]).replace(tzinfo=k.OST)
            berichte[tag, row["MATCHUP"]][zeit][team][nba.norm(row["PLAYER"])] = row[
                "STATUS"
            ]

    starts = {}
    for x in a:
        tag = x["Date"][:10]
        match = x["Away"] + "@" + x["Home"]
        if tag not in tage:
            continue
        start = d(x["Commence"]).astimezone(k.OST)
        assert start.date().isoformat() == tag
        buch = [float(x[y + " Odds"]) for y in ("Over", "Under")]
        if min(map(abs, buch)) < 100 or not x["Line"] or float(x["Line"]).is_integer():
            continue
        qs = [round(1 + (q / 100 if q > 0 else -100 / q), 2) for q in buch]
        if not 1 <= sum(1 / q for q in qs) <= 1.20:
            continue
        starts[tag, match] = start
        for seite, q in [("over", qs[0])]:
            preise[tag, match].append(
                (start, x["Player"], float(x["Line"]), seite, q, "PropEdge")
            )
    tipps = []
    spiele = []
    grund = Counter()
    for tag in sorted(set(x[0] for x in preise)):
        if zonen:
            saison.vor(tag)
        hist = nba.gruppen({i: v for i, v in daten.items() if i[1] < tag})
        rollen = nba.rollenvergleich(hist)
        profile = matchup.profile(hist)
        for (day, match), vals in sorted(preise.items()):
            if day != tag:
                continue
            start = starts[tag, match]
            teams = sorted(match.split("@"))

            ber = [
                u
                for u, v in berichte[tag, match].items()
                if u <= start - timedelta(minutes=15) and sorted(v) == teams
            ]
            if not ber:
                grund["ohne Bericht"] += 1
                continue
            stamp = max(ber)
            verletzte = berichte[tag, match][stamp]
            status = {}
            lookup = defaultdict(list)
            for pid, p in hist.items():
                if p["team"] in teams:
                    lookup[nba.norm(p["name"])].append(pid)
                    m = verletzte[p["team"]].get(nba.norm(p["name"]))
                    if m and m != "Available":
                        status[pid] = ["aus" if m == "Out" else "fraglich", tag]
            linien = defaultdict(dict)
            for zeit, name, linie, seite, q, buch in vals:
                if float(linie).is_integer() or len(lookup[nba.norm(name)]) != 1:
                    continue
                pid = lookup[nba.norm(name)][0]
                if pid in status:
                    continue
                linien[pid, linie, seite][buch] = q
            if not linien:
                continue
            sid = tag + "-" + match
            spiel = dict(spieler=hist, rollen=rollen, stand=tag,
                         einsatz=dict(stand=stamp.isoformat(), status=status),
                         tipps=[dict(id=pid, spiel=sid, zeit=start.isoformat())
                                for pid, _, _ in linien])
            nba.gold_sichern(spiel, stamp)
            spiele.append(sid)
            for (pid, linie, _), kurse in linien.items():
                vergleich = spiel["goldForm"][sid].get(pid)
                if not vergleich:
                    continue
                p = hist[pid]
                serie = [int(y[3] > linie) for y in p["tage"][:20]]
                if len(serie) < 20:
                    grund["weniger als 20 Einsätze"] += 1
                    continue
                t = dict(serie=serie, teams=teams, team=p["team"], spiel=sid,
                         name=p["name"], id=pid, linie=linie, markt="Über",
                         kurse=kurse, zeit=start.isoformat(), alt=False,
                         bericht=stamp.isoformat(), vergleich=vergleich,
                         abstand=round(100*(sum(serie)/20-1/max(kurse.values())),1))
                m = nba.schaetzung(t, p, rollen.get(pid, {}), status)
                if m:
                    t["modell"] = m
                    v = matchup.prognose(t, p, rollen.get(pid, {}), profile)
                    if v:
                        if zonen:
                            t["matchup"] = v
                            profil = saison.profil(t, rollen.get(pid, {}), hist)
                            if "wurf" in profil and "mit" in profil:
                                if neu := offensive.prognose(t, profil, p["tage"]):
                                    volumen[sid+"|"+pid] = {k:neu[k] for k in ("mindestwurf","sicherheit","voll","kombiniert")}
                                    simulation[sid+"|"+pid] = [neu["rolle"], neu["simulation"]]
                                test[sid+"|"+pid] = w.prognosen(t, profil, p["tage"])
                        t["matchup"] = {feld:v[feld] for feld in ("wert","abstand","wuerfe","defense","liga","gegner")}
                # Tatsächliche Punkte erst nach der Auswahl zuordnen.
                erg = daten.get((pid, tag))
                if not erg or sorted(erg[1:3]) != teams or erg[1]!=p["team"]:
                    grund["ohne eindeutigen Einsatz"] += 1
                    continue
                if m:
                    t["modell"] = {feld:m[feld] for feld in ("wert","abstand")}
                t["wert"] = erg[3]
                tipps.append(t)
    assert len(tipps) == len({(t["spiel"], t["id"]) for t in tipps})
    print(len(spiele),len(tipps),len({t["zeit"][:10] for t in tipps}),grund)
    if zonen:
        alt = json.loads(Path("data/gold-archiv.json").read_text(encoding="utf8"))["tipps"]
        assert alt == tipps, "Archiv passt nicht zu den Ausgangsdaten"
        ergebnis = {key: test[key] for t in alt if (key := t["spiel"]+"|"+t["id"]) in test}
        print("Zonen und Rolle", len(ergebnis))
        basis = json.loads(Path("data/zonen-test.json").read_text(encoding="utf8"))
        assert basis == {k:v[:4] for k,v in ergebnis.items()}
        neu = {k:v[4:] for k,v in ergebnis.items() if len(v)==7}
        print("Rotation und Verteilung",len(neu))
        simulation = {k:simulation[k] for k in neu if k in simulation}
        Path("data/volumen-test.json").write_text(json.dumps(
            {k:volumen[k] for k in simulation},separators=(",",":")),encoding="utf8")
        print("Simulation",len(simulation))
        Path("data/offensive-test.json").write_text(json.dumps(simulation,separators=(",",":")),encoding="utf8")
        Path("data/rotation-test.json").write_text(json.dumps(neu, separators=(",", ":")), encoding="utf8")
        return
    Path("data/gold-archiv.json").write_text(json.dumps(
        dict(spiele=spiele, tipps=tipps, ausgelassen=grund), ensure_ascii=False,
        separators=(",",":")),encoding="utf8")


if __name__ == "__main__":
    import sys
    erstellen("--zonen" in sys.argv)
