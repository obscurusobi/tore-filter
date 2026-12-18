"""Manuelle Stichprobe für abgeschlossene Fußballspiele. Keine Rohverläufe speichern."""
import argparse
import json
import math
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

import app

ANBIETER = "winamax.de"
MAX_SPIELE = 10
CACHE = Path("data/quotenprobe.json")
ZIELE = ("1.5", "2.5", "1", "X", "2")


def zeit(wert):
    if not isinstance(wert, str):
        return None
    try:
        dt = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, OverflowError):
        return None


def katalog(maerkte):
    ids = {k: [] for k in ZIELE}
    for m in maerkte:
        if m["sportId"] != 10 or m["period"] != "fulltime" or m.get("playerProp"):
            continue
        for o in m["outcomes"]:
            name = o["outcomeName"]
            if m["marketType"] == "totals" and name.lower() == "over" and m["handicap"] in (1.5, 2.5):
                ziel = str(m["handicap"])
            elif m["marketType"] == "1x2" and name in ("1", "X", "2") and not m.get("handicap"):
                ziel = name
            else:
                continue
            ids[ziel].append([str(m["marketId"]), str(o["outcomeId"])])
    return ids


def zuordnung(s, plan):
    start = zeit(s["anstoss"])
    passend = []
    for f in plan:
        if f.get("statusId") != 2 or not f.get("fixtureId") or zeit(f["startTime"]) != start:
            continue
        if s.get("fixtureId") and s["fixtureId"] != f["fixtureId"]:
            continue
        if all(app.aehnlich(s[k], f[n]) > 0.6 for k, n in
               (("heim", "participant1Name"), ("gast", "participant2Name"))):
            passend.append(f)
    if len(passend) != 1:
        return {"status": "mehrdeutig" if passend else "keine Zuordnung"}
    f = passend[0]
    echt = zeit(f.get("trueStartTime"))
    return dict(fixtureId=f["fixtureId"], grenze=min(start, echt or start).isoformat(),
                heim=f["participant1Name"], gast=f["participant2Name"])


def preis(reihe, grenze, tipp=None):
    """Letzter Zustand vor Anpfiff. Keine alte Quote bei gesperrtem Markt."""
    if not reihe:
        return "fehlt", None
    if not isinstance(reihe, list):
        return "Format", None
    vorher = []
    for eintrag in reihe:
        dt = zeit(eintrag.get("createdAt"))
        if dt is None:
            return "Zeit unklar", None
        if dt < grenze and (tipp is None or dt <= tipp):
            vorher.append((dt, eintrag))
    if not vorher:
        return "zu spät", None
    letzte = max(dt for dt, _ in vorher)
    werte = [e for dt, e in vorher if dt == letzte]
    if len(werte) != 1:
        return "mehrdeutig", None
    e = werte[0]
    if e.get("active") is not True:
        return "inaktiv", None
    p = e.get("price")
    if type(p) not in (float, int) or not math.isfinite(p) or p <= 1:
        return "ungültig", None
    return "aktiv", dict(preis=p, zeit=letzte.isoformat())


def pruefen(daten, spiel, ids, tipp=None):
    if daten.get("fixtureId") != spiel["fixtureId"]:
        return {"status": "falsche ID"}
    anbieter = daten.get("bookmakers", {}).get(ANBIETER)
    if not anbieter:
        return {"status": "Anbieter fehlt"}
    maerkte = anbieter["markets"]
    ergebnis = {}
    for ziel, paare in ids.items():
        reihen = [maerkte.get(m, {}).get("outcomes", {}).get(o, {}).get("players", {}).get("0")
                  for m, o in paare]
        vorhanden = [r for r in reihen if r]
        if len(vorhanden) > 1:
            ergebnis[ziel] = "mehrdeutig"
        elif not vorhanden:
            ergebnis[ziel] = "fehlt" if paare else "kein Katalogeintrag"
        else:
            ergebnis[ziel] = preis(vorhanden[0], zeit(spiel["grenze"]), tipp)[0]
    return dict(status="geprüft", maerkte=ergebnis)


def vorbereiten(h, bericht):
    jetzt = datetime.now(timezone.utc)
    monat = jetzt.strftime("%Y-%m")
    if h.get("oddspapi", {}).get(monat, 0) + 2 > app.OP_PRO_MONAT or app.OP_PRO_LAUF < 2:
        raise RuntimeError("Budget")
    fertig = [(k, s) for k, s in h["spiele"].items() if s.get("ergebnis") and zeit(s["anstoss"]) < jetzt]
    fertig.sort(key=lambda x: zeit(x[1]["anstoss"]), reverse=True)
    if not fertig:
        raise ValueError("Keine Ergebnisse")
    ende = zeit(fertig[0][1]["anstoss"]).date() + timedelta(days=1)
    auswahl = [(k, s) for k, s in fertig if (ende-zeit(s["anstoss"]).date()).days <= 8][:MAX_SPIELE]
    anfang = zeit(auswahl[-1][1]["anstoss"]).date()
    bericht["budget"] += 1
    bericht["katalog"] = katalog(app.op("markets"))
    bericht["budget"] += 1
    plan = app.op("fixtures", sportId=10, statusId=2, **{"from": str(anfang), "to": str(ende)})
    zugeordnet = {k: zuordnung(s, plan) for k, s in auswahl}
    anzahl = Counter(x.get("fixtureId") for x in zugeordnet.values())
    bericht["spiele"] = {k: ({"status": "mehrfach zugeordnet"} if x.get("fixtureId")
                              and anzahl[x["fixtureId"]] > 1 else x) for k, x in zugeordnet.items()}


def lauf(wiederholen=False):
    bericht = dict(budget=0, abrufe=0, anbieter=ANBIETER, stand=datetime.now(timezone.utc).isoformat())
    try:
        if CACHE.exists():
            alt = json.loads(CACHE.read_text(encoding="utf-8"))
            bericht.update(katalog=alt["katalog"], spiele=alt["spiele"])
            if wiederholen:
                for spiel in bericht["spiele"].values():
                    if spiel.get("fixtureId"):
                        spiel.pop("status", None)
                        spiel.pop("maerkte", None)
        else:
            vorbereiten(app.laden(), bericht)
        for k, spiel in list(bericht["spiele"].items())[:MAX_SPIELE]:
            if not spiel.get("fixtureId") or spiel.get("status") in ("geprüft", "Anbieter fehlt"):
                continue
            if bericht["abrufe"]:
                time.sleep(5)
            bericht["abrufe"] += 1
            daten = app.op("historical-odds", fixtureId=spiel["fixtureId"], bookmakers=ANBIETER)
            spiel.update(pruefen(daten, spiel, bericht["katalog"]))
            print(k, spiel["status"], spiel.get("maerkte", {}), flush=True)
    except Exception as e:
        bericht["fehler"] = f"HTTP {e.code}" if isinstance(e, HTTPError) else type(e).__name__
        print("Abbruch", bericht["fehler"])
        return 1
    finally:
        print("Kontingent", bericht["budget"], "Historien", bericht["abrufe"])
        Path("probe.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wiederholen", action="store_true", help="Gespeicherte IDs erneut prüfen")
    raise SystemExit(lauf(parser.parse_args().wiederholen))
