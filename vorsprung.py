"""Heimfilter aus Phase 5.3 und einmalige Quotenstichprobe."""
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
        zeile = dict(name=x["team"]+" – "+x["favorit"], zeit=wettkonto.zeit(x["anstoss"]).isoformat(),
                     status="abgerechnet", sieg=x["sieg"], zwei=x["zwei"])
        modell.append(zeile)
        s = archiv.get(x["liga"]+"-"+x["id"])
        if not s:
            continue
        preis = s.get("quote")
        if (s["status"] == "aktiv" and preis and wettkonto.zeit(preis["zeit"]) < wettkonto.zeit(s["grenze"])
                <= wettkonto.zeit(x["anstoss"]) and preis["preis"] > 1):
            historisch.append(dict(zeile, quote=str(preis["preis"])))
        else:
            historisch.append(dict(zeile, status="ohne Quote"))
    return {"Heimfilter · Winamax Dezember 2026": historisch, "Heimfilter · Modellquote": modell}
