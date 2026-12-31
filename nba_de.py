"""Stichprobe der deutschen NBA-Märkte, ohne Schlüssel oder Rohdaten im Log."""
from datetime import datetime, timezone, timedelta
import nba

DE = "tipico_de,winamax_de,betano_de,bwin_de,interwetten_de,merkurbets_de"


def probe():
    h = {}
    jetzt = datetime.now(timezone.utc)
    spiele = sorted((s for s in nba.api(h) if jetzt+timedelta(minutes=10)<datetime.fromisoformat(s["commence_time"])<jetzt+timedelta(hours=24)),key=lambda s:s["commence_time"])
    if not spiele or h["rest"]<25:
        print("Keine Stichprobe möglich")
        return
    for s in spiele[1:3]:
        event = nba.api(h,"/"+s["id"]+"/odds",bookmakers=DE, markets="player_points,player_double_double,totals",oddsFormat="decimal")
        print(s["home_team"],s["away_team"],len(event["bookmakers"]))
        for b in event["bookmakers"]:
            print(b["key"],b["title"],[(m["key"],len(m["outcomes"])) for m in b["markets"]])


if __name__=="__main__":
    try:

        import app
        books=app.op("bookmakers")
        print("Tipico",str([b for b in books if "tipico" in str(b).lower()])[:500])
        ms=app.op("markets",sportId=11)
        print([(m["marketId"],m["marketType"],m["period"],m["handicap"]) for m in ms if m["marketId"] in (111702,111714,112602,112603,112200,112202)])
        print([m for m in ms if "double" in m.get("marketName","").lower() and m["sportId"]==11 and m.get("playerProp")][:1])
        print([m for m in ms if m.get("handicap")==220.5 and m["sportId"]==11 and m["period"]=="result"][:1])
    except Exception as e:
        print(type(e).__name__,getattr(e,"code",""))
        raise SystemExit(1)
