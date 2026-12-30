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
        zeile = dict(liga=x["liga"], name=x["team"]+" – "+x["favorit"], zeit=wettkonto.zeit(x["anstoss"]).isoformat(),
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
