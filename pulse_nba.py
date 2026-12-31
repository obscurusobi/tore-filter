"""Zwei Ligaabfragen je Termin, ohne Einzelabrufe pro Partie."""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

QUELLEN = {"Winamax DE": "winamax-de", "Tipico DE": "tipico-de"}
zeit = datetime.fromisoformat


def tag(t):
    return str((t.astimezone(timezone.utc)-timedelta(hours=12)).date())


def faellig(h, jetzt):
    plan = h.get("pulsePlan", {})
    if plan.get("tag") == tag(jetzt):
        if plan["anzahl"] >= 7 or jetzt-zeit(plan["stand"]) < timedelta(minutes=18):
            return False
    starts = sorted({zeit(s["zeit"]) for s in h.get("gesamt", {}).values()
                     if tag(zeit(s["zeit"])) == tag(jetzt) and zeit(s["zeit"]) > jetzt})
    if not starts:
        return False
    # Bei verspäteten Läufen keine verpassten Termine nachholen.
    termine = [starts[0]-timedelta(minutes=m) for m in (180, 90, 45)]
    termine += [s-timedelta(minutes=25) for s in starts]
    if plan.get("tag") != tag(jetzt):
        return jetzt >= min(termine) or any(t["zeit"] and zeit(t["zeit"]) in starts for t in h.get("tipps", []))
    return any(zeit(plan["stand"]) < t <= jetzt for t in termine)


def laden(code, key):
    url = f"https://api.pulsescore.net/api/{code}/basketball/leagues/NBA/events"
    with urlopen(Request(url, headers={"X-Secret":key, "Accept":"application/json"}), timeout=25) as r:
        return json.load(r)["events"]


def angebote(event, buch):
    gruppen = {}
    for m in event["markets"]:
        if m.get("period") != "FULL_TIME" or not m.get("isActive"):
            continue
        art = {"PLAYER_POINTS":"player_points", "PLAYER_DOUBLE_DOUBLE":"player_double_double",
               "OVER_UNDER":"totals"}.get(m.get("canonicalMarket"))
        if not art:
            continue
        for o in m["selections"]:
            if not o.get("isActive") or o.get("suspended") or (o.get("odds") or 0) <= 1:
                continue
            name = (m.get("moreInfo") or {}).get("player")
            seite = o.get("canonicalOutcome")
            if art == "player_double_double" and seite == "OTHER" and buch == "Winamax DE":
                name, seite = o["rawName"], "YES"
            if art != "totals" and not name:
                continue
            if seite not in (("YES","NO") if art == "player_double_double" else ("OVER","UNDER")):
                continue
            linie = o.get("line", m.get("line"))
            if art != "player_double_double" and not isinstance(linie,(int,float)):
                continue
            gruppen.setdefault(art, []).append(dict(description="Aday Mara" if name=="Aday Mara Gomez" else name or "", name=seite.title(),
                                                      point=linie, price=o["odds"]))
    return dict(title=buch, markets=[dict(key=k,outcomes=v) for k,v in gruppen.items()])


def schluessel(t):
    return t["id"],t["markt"],t["linie"]


def einbauen(h, sid, books, jetzt, nba):
    s = h["gesamt"][sid]
    alt = {schluessel(t):t for t in h["tipps"] if t["spiel"]==sid}
    namen = {b["title"] for b in books}
    event = dict(id=sid, commence_time=s["zeit"],bookmakers=books)
    for k,team in zip(("home_team","away_team"),s["teams"]):
        event[k] = next(n for n,v in nba.TEAMS.items() if v==team)
    neu = {schluessel(t):t for t in nba.analysieren(event,h["spieler"],jetzt)}
    stand = jetzt.isoformat()
    for key in alt.keys() | neu.keys():
        t = alt.get(key) or neu[key]
        vorher = dict(t["kurse"])
        for feld in ("kurse","nein"):
            werte = dict(neu.get(key,{}).get(feld,{}))
            werte.update({b:q for b,q in t.get(feld,{}).items() if b not in namen})
            if werte or feld in t:
                t[feld] = werte
        if key not in alt:
            h["tipps"].append(t)
        if not t["kurse"]:
            continue
        for b,q in t["kurse"].items():
            if b in namen:
                t.setdefault("pulseZeit",{})[b]=stand
                verlauf = t.setdefault("pulse",{}).setdefault(b,[])
                if not verlauf or verlauf[-1][1]!=q:
                    verlauf.append([stand,q])
        if key in neu or vorher != t["kurse"]:
            t["stand"]=stand
            t["abstand"]=round(100*(sum(t["serie"])/len(t["serie"])-1/max(t["kurse"].values())),1)
            t["statistisch"]=not t["alt"] and len(t["serie"])==20 and sum(t["serie"][:10])>=7 and t["abstand"]>=10
    h["tipps"][:]=[t for t in h["tipps"] if t["spiel"]!=sid or t["kurse"]]
    paare = {l["linie"]:[v for v in l["kurse"] if v[0] not in namen] for l in s["linien"]}
    for l in nba.gesamt.angebote(event):
        paare.setdefault(l["linie"],[]).extend(l["kurse"])
    s["linien"] = sorted([dict(linie=k,kurse=v) for k,v in paare.items() if v],
                         key=lambda l:(-len(l["kurse"]),l["linie"]))
    s["stand"]=stand
    print("PulseScore",s["teams"],sorted(namen),len(neu),"Spielerangebote")


def aktualisieren(h, jetzt, nba):
    key = os.getenv("PULSESCORE_KEY")
    if not key or not faellig(h,jetzt):
        return
    plan=h.get("pulsePlan",{})
    n=plan["anzahl"] if plan.get("tag")==tag(jetzt) else 0
    h["pulsePlan"]=dict(tag=tag(jetzt),stand=jetzt.isoformat(),anzahl=n+1)
    spiele={}
    for buch,code in QUELLEN.items():
        try:
            for e in laden(code,key):
                start=zeit(e["startTime"])
                if e["league"]!="NBA" or e.get("live") or start<=jetzt:
                    continue
                teams=[nba.TEAMS.get(e[k].split()[-1]) for k in ("home","away")]
                for sid,s in h["gesamt"].items():
                    termin=zeit(s["zeit"])
                    if (s["teams"]==teams and jetzt<termin and tag(termin)==tag(jetzt)
                            and abs(termin-start)<=timedelta(minutes=45)):
                        spiele.setdefault(sid,{})[buch]=angebote(e,buch)
        except Exception as exc:
            print("::warning::PulseScore",buch,type(exc).__name__)
    for sid,books in spiele.items():
        nun=datetime.now(timezone.utc)
        if zeit(h["gesamt"][sid]["zeit"])>nun:
            einbauen(h,sid,list(books.values()),nun,nba)
