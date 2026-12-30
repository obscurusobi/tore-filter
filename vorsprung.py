"""Heimfilter aus Phase 5.3 und historische Heimquoten 2026."""
import json
from datetime import datetime
from pathlib import Path

import aussenseiter as a
import torverlauf as tv
import wettkonto


def spiele():
    for liga, (_, _, ab) in a.LIGEN.items():
        daten = a.laden(liga)
        plan = {m["id"]: m for m in daten}
        for x in tv.analysieren(daten, datetime.now(a.BERLIN), ab, 4)[0]:
            if x["heimfilter"]:
                yield dict(x, liga=liga, anstoss=plan[x["id"]]["anstoss"])


def vergleich():
    archiv = json.loads(Path(__file__).with_name("data").joinpath("sieg.json").read_bytes())
    modell, historisch = [], []
    for x in sorted(spiele(), key=lambda s: (s["anstoss"], s["liga"], s["id"])):
        zeile = dict(merkmale=x["merkmale"], liga=x["liga"], schnitt=x["schnitt"], name=x["team"]+" – "+x["favorit"], zeit=wettkonto.zeit(x["anstoss"]).isoformat(),
                     status="abgerechnet", sieg=x["sieg"], zwei=x["zwei"])
        modell.append(zeile)
        if not x["tag"].startswith("2026-"):
            continue
        s = archiv.get(x["liga"]+"-"+x["id"], {})
        historisch.append(mit_quote(zeile, s))
    return {"Heimfilter · Winamax 2026": historisch, "Heimfilter · Modellquote": modell}


def mit_quote(zeile, s):
    """Verlegte Spiele, unklare Meldungen und fehlende Preise bleiben außerhalb der Bilanz."""
    preis = s.get("quote") or {}
    start = wettkonto.zeit(zeile["zeit"])
    grenze = wettkonto.zeit(s.get("grenze"))
    zeit = wettkonto.zeit(preis.get("zeit"))
    wert = wettkonto.quote(preis.get("preis"))
    if s.get("status") != "aktiv":
        return dict(zeile, status="ohne Quote", grund=s.get("status", "nicht erfasst"))
    if (not wert or not zeit or not grenze or not start or not zeit < grenze <= start
            or wettkonto.zeit(s.get("anstoss")) != start):
        return dict(zeile, status="unklar")
    return dict(zeile, quote=wert, preiszeit=zeit.isoformat())

def vormerken(h, tage, jetzt):
    """Erste Auswahl einfrieren, unabhängig vom Erfolg der Quotensuche."""
    archiv = h.setdefault("heimtest", {})
    neu = []
    for liga, (_, _, ab) in a.LIGEN.items():
        daten = a.laden(liga)
        plan = {m["id"]: m for m in daten}
        for x in tv.analysieren(daten, jetzt, ab, tage)[1]:
            key = liga + "-" + x["id"]
            start = wettkonto.zeit(plan[x["id"]]["anstoss"])
            if key in archiv or not x["heimfilter"] or not start or start <= jetzt:
                continue
            archiv[key] = dict(merkmale=x.get("merkmale", {}).copy(), liga=liga, id=x["id"], heim=x["team"], gast=x["favorit"],
                               zeit=start.isoformat(), stand=jetzt.isoformat(),
                               schnitt=x["schnitt"], abstand=x["abstand"])
            neu.append(archiv[key])
    return sorted(neu, key=lambda x: x["zeit"])


def zukunft(h):
    archiv = h.get("heimtest", {})
    plan = {(liga, m["id"]): m for liga in {x["liga"] for x in archiv.values()} for m in a.laden(liga)}
    liste = []
    for x in sorted(archiv.values(), key=lambda s: s["zeit"]):
        m = plan.get((x["liga"], x["id"]))
        start, stand = wettkonto.zeit(x["zeit"]), wettkonto.zeit(x["stand"])
        z = dict(merkmale=x.get("merkmale", {}), name=x["heim"]+" – "+x["gast"], liga=x["liga"], zeit=x["zeit"],
                 schnitt=x["schnitt"], status="offen", sieg=False, zwei=False)
        liste.append(z)
        if not m or not stand or not start or stand >= start or wettkonto.zeit(m["anstoss"]) != start:
            z["status"] = "unklar"
            continue
        preis = wettkonto.quote(x.get("quote"))
        abruf = wettkonto.zeit(x.get("preiszeit"))
        if preis and abruf and stand <= abruf < start:
            z.update(quote=preis, preiszeit=x["preiszeit"])
        if not m["h"]:
            continue
        if m["folge"] == "?":
            z["status"] = "unklar"
            continue
        info = tv.ereignisse(m, True)
        z.update(sieg=info["sieg"], zwei=info["zwei"],
                 status="abgerechnet" if "quote" in z else "ohne Quote")
    return liste
