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

    probe = plan(sportId=10, **{"from":"2026-12-12","to":"2026-12-21"})
    ligen = {}
    for key, s in archiv.items():
        for f in probe:
            if f["fixtureId"] == s.get("fixtureId"):
                ligen.setdefault(key.split("-")[0], set()).add(f["tournamentId"])
    ((markt, auswahl),) = json.loads(q.CACHE.read_bytes())["katalog"]["1"]
    for liga in ("bl1", "bl2", "bl3"):
        turnier, = ligen[liga]
        daten = plan(tournamentId=turnier, **{"from":"2026-01-01","to":"2026-12-31"})
        print(liga, turnier, len(daten), flush=True)
        for x in vorsprung.spiele():
            key = liga+"-"+x["id"]
            if liga != x["liga"] or not x["tag"].startswith("2026-") or key in archiv:
                continue
            s = q.zuordnung(dict(heim=x["team"], gast=x["favorit"], anstoss=x["anstoss"]), daten)
            archiv[key] = dict(s, anstoss=x["anstoss"])
            if not s.get("fixtureId"):
                print(key, x["team"], x["favorit"], [(f["participant1Name"], f["participant2Name"])
                      for f in daten if q.zeit(f["startTime"])==q.zeit(x["anstoss"])], flush=True)
    ids = [s["fixtureId"] for s in archiv.values() if s.get("fixtureId")]
    if len(ids)!=len(set(ids)):
        raise ValueError("Doppelte ID")
    for key,s in archiv.items():
        if not s.get("fixtureId") or "quote" in s:
            continue
        if bericht["abrufe"]:
            time.sleep(2.3)
        bericht["abrufe"] += 1
        d = q.app.op("historical-odds", fixtureId=s["fixtureId"], bookmakers=q.ANBIETER)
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
