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
        sports=[dict(sportId=11,name="basketball")]
        print("Basketball", [s for s in sports if "basketball" in str(s).lower()][:1])
        sid=next(s["sportId"] for s in sports if "basketball" in str(s).lower() and "3x3" not in str(s).lower())
        now=datetime.now(timezone.utc)
        spiele=app.op("fixtures",sportId=sid,**{"from":now.date().isoformat(),"to":(now.date()+timedelta(days=2)).isoformat()})
        f=next(s for s in spiele if "NBA" in str(s) and s["statusId"]==0 and datetime.fromisoformat(s["startTime"])>now)
        print(f["participant1Name"],f["participant2Name"])
        daten=app.op("odds",fixtureId=f["fixtureId"])
        print("Anbieter",[k for k in daten["bookmakerOdds"] if "winamax" in k or "tipico" in k or k.endswith(".de")])
        print("Felder",list(daten),str(daten.get("players"))[:240])
        for k,b in daten["bookmakerOdds"].items():
            if k.endswith(".de") or "tipico" in k:
                ids=[i for i,m in b["markets"].items() if any(set(o.get("players",{}))-{"0"} for o in m.get("outcomes",{}).values())]
                print(k,len(ids),ids[:10])
                if ids and k in ("tipico","winamax.de","bet365.de"):print(str(b["markets"][ids[0]])[:360])
        ms=app.op("markets",sportId=11)
        print("Typen",list({(m.get("marketType"),m.get("marketName","")[:28]) for m in ms if m.get("playerProp") and m.get("sportId")==11})[:12])
        print("Beispiel",str(next((m for m in ms if m.get("sportId")==11 and m.get("playerProp")),None))[:450])
    except Exception as e:
        print(type(e).__name__,getattr(e,"code",""))
        raise SystemExit(1)
