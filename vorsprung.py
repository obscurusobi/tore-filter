"""Heimfilter aus Phase 5.3 und einmalige Quotenstichprobe."""
import json
import time
from pathlib import Path

import quotenprobe as q
import torverlauf as tv,aussenseiter as a
from datetime import datetime
def spiele():
 for liga,(_,_,ab) in a.LIGEN.items():
    daten=a.laden(liga)
    plan={m["id"]:m for m in daten}
    for x in tv.analysieren(daten,datetime.now(a.BERLIN),ab,4)[0]:
        if x["heimfilter"]:
            yield dict(x,liga=liga,anstoss=plan[x["id"]]["anstoss"])


def probe():
    monat = datetime.now(q.timezone.utc).strftime("%Y-%m")
    if q.app.laden()["oddspapi"].get(monat, 0) >= q.app.OP_PRO_MONAT:
        raise RuntimeError("Budget")
    plan = q.app.op("fixtures", sportId=10, statusId=2, **{"from":"2026-12-12","to":"2026-12-21"})
    ((markt, auswahl),) = json.loads(q.CACHE.read_bytes())["katalog"]["1"]
    bericht = {}
    for x in sorted(spiele(), key=lambda s:s["anstoss"]):
        if not "2026-12-12" <= x["tag"] <= "2026-12-20":
            continue
        s = q.zuordnung(dict(heim=x["team"], gast=x["favorit"], anstoss=x["anstoss"]), plan)
        bericht[x["liga"]+"-"+x["id"]] = s
        if not s.get("fixtureId"):
            continue
        time.sleep(5)
        d = q.app.op("historical-odds", fixtureId=s["fixtureId"], bookmakers=q.ANBIETER)
        if d.get("fixtureId") != s["fixtureId"]:
            raise ValueError("ID")
        m = d.get("bookmakers", {}).get(q.ANBIETER, {}).get("markets", {}).get(markt, {})
        r = m.get("outcomes", {}).get(auswahl, {}).get("players", {}).get("0")
        s["status"], s["quote"] = q.preis(r, q.zeit(s["grenze"]))
    Path("sieg.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    try:
        probe()
    except Exception as e:
        print(type(e).__name__, getattr(e, "code", ""))
        raise SystemExit(1)
