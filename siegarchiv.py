"""Einmalige Ergänzung des Heimquotenarchivs."""
import json
import time
from pathlib import Path
from datetime import datetime, timezone

import quotenprobe as q
import vorsprung


def sammeln(bericht):
    archiv = bericht["spiele"]
    monat = datetime.now(timezone.utc).strftime("%Y-%m")
    rest = q.app.OP_PRO_MONAT - q.app.laden()["oddspapi"].get(monat, 0)
    def plan(**params):
        if bericht["budget"] >= min(rest, 5, q.app.OP_PRO_LAUF):
            raise RuntimeError("Limit")
        bericht["budget"] += 1
        return q.app.op("fixtures", statusId=2, **params)

    ((markt, auswahl),) = json.loads(q.CACHE.read_bytes())["katalog"]["1"]
    for liga, turnier in (("bl1", 35), ("bl3", 491)):
        fehlend = [x for x in vorsprung.spiele() if x["liga"] == liga and x["tag"].startswith("2026-")
                   and not archiv[liga+"-"+x["id"]].get("fixtureId")]
        if not fehlend:
            continue
        daten = plan(tournamentId=turnier, **{"from":"2026-01-01","to":"2026-12-31"})
        for x in fehlend:
            name = "1. FC Cologne" if x["team"] == "1. FC Köln" else x["team"]
            s = q.zuordnung(dict(heim=name, gast=x["favorit"], anstoss=x["anstoss"]), daten)
            archiv[liga+"-"+x["id"]] = dict(s, anstoss=x["anstoss"])
            if not s.get("fixtureId"):
                print(x["team"], [(f["participant2Name"], f["startTime"]) for f in daten
                                  if q.app.aehnlich(x["team"],f["participant1Name"]) > .8], flush=True)
    ids = [s["fixtureId"] for s in archiv.values() if s.get("fixtureId")]
    if len(ids)!=len(set(ids)):
        raise ValueError("Doppelte ID")
    for key,s in archiv.items():
        if not s.get("fixtureId") or "quote" in s:
            continue
        if bericht["abrufe"]:
            time.sleep(2.3)
        bericht["abrufe"] += 1
        try:
            d = q.app.op("historical-odds", fixtureId=s["fixtureId"], bookmakers=q.ANBIETER)
        except q.HTTPError as e:
            if e.code != 404:
                raise
            s.update(status="keine Historie", quote=None)
            print(key, "404", flush=True)
            continue
        if d.get("fixtureId") != s["fixtureId"]:
            raise ValueError("ID")
        m = d.get("bookmakers", {}).get(q.ANBIETER, {}).get("markets", {}).get(markt, {})
        r = m.get("outcomes", {}).get(auswahl, {}).get("players", {}).get("0")
        s["status"], s["quote"] = q.preis(r, q.zeit(s["grenze"]))
        print(key, s["status"], flush=True)


if __name__ == "__main__":
    bericht = dict(budget=0, abrufe=0, spiele=json.loads(Path("data/sieg.json").read_bytes()))
    try:
        sammeln(bericht)
    except Exception as e:
        print(type(e).__name__, getattr(e, "code", ""))
        raise SystemExit(1)
    finally:
        Path("bericht.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=2), encoding="utf-8")
