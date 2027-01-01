"""Separates Minutenmodell für Punktewetten. Nur abgeschlossene frühere NBA-Tage."""
import csv
from collections import defaultdict
from datetime import date, datetime
from io import StringIO
from statistics import mean, NormalDist, pstdev
from nba_fehler import tag, historie, vergleich


def laden(log, wechsel):
    starts = defaultdict(set)
    for r in csv.DictReader(StringIO(wechsel)):
        if r["period"] == "1" and float(r["clock_in"]) == 720:
            starts[r["game_id"], r["team_id"]].add(r["player_id"])
    spiele = defaultdict(dict)
    for r in csv.DictReader(StringIO(log)):
        if float(r["min"] or 0) <= 0:
            continue
        key = r["game_id"], r["team_id"]
        if len(starts[key]) == 5:
            team = spiele[r["game_id"]].setdefault(r["team_abbreviation"], {})
            team[r["player_id"]] = (float(r["min"]), int(r["player_id"] in starts[key]),
                                    int(r["pts"]), r["game_date"])
    daten = defaultdict(list)
    for teams in spiele.values():
        if len(teams) != 2:
            continue
        a, b = [sum(x[2] for x in team.values()) for team in teams.values()]
        for name, team in teams.items():
            daten[name].append([next(iter(team.values()))[3], abs(a-b),
                                {i:x[:2] for i,x in team.items()}])
    return {k:sorted(v, key=lambda x:x[0], reverse=True) for k,v in daten.items()}


def prognose(t, daten, archiv):
    m = t.get("matchup") or {}
    if t["markt"] == "DD" or not m.get("minuten") or not m.get("punkte") or not m.get("wert"):
        return
    bis, pid = tag(t), t["id"]
    tage = [r for r in daten.get(t["team"], []) if r[0] < bis.isoformat()]
    spiele = [r for r in tage if pid in r[2]][:20]
    if len(spiele)<5 or (bis-date.fromisoformat(tage[0][0])).days>10:
        return
    stars = set((t.get("modell") or {}).get("stars", []))
    # Jüngere Spiele und vergleichbare Ausfälle zählen stärker.
    gewichte = [(0.86**i)*(2 if stars and stars.isdisjoint(team) else 1)
                for i,(_,_,team) in enumerate(spiele)]
    start = sum(w*r[2][pid][1] for w,r in zip(gewichte,spiele))/sum(gewichte)
    eng = mean(d<=8 for _,d,_ in tage[:20])
    def schnitt(rows):
        return mean(r[2][pid][0] for r in rows) if rows else None
    rotation = 0
    for s, anteil in enumerate((1-start,start)):
        gruppe = [r for r in spiele if r[2][pid][1]==s]
        for knapp, gewicht in ((True,eng),(False,1-eng)):
            teil = [r for r in gruppe if (r[1]<=8)==knapp]
            rotation += anteil*gewicht*(sum(r[2][pid][0] for r in teil)+
                                        3*(schnitt(gruppe) or m["minuten"]))/(len(teil)+3)
    trend = sum(w*r[2][pid][0] for w,r in zip(gewichte,spiele))/sum(gewichte)
    letzte = [r[2][pid][0] for r in spiele]
    pause = (bis-date.fromisoformat(spiele[0][0])).days
    minuten = .4*m["minuten"]+.35*trend+.25*rotation
    if pause>=10:
        minuten = min(minuten, m["minuten"]*.9)
    minuten = max(1,min(48,minuten))
    punkte = m["punkte"]*min(1.35,max(.65,minuten/m["minuten"]))
    alt = archiv.get(pid,{})
    fehler = [alt[d][1] for d in sorted(alt,reverse=True) if d<bis][:20]
    n = len(fehler)
    richtung = 1 if t["markt"]=="Über" else -1
    diff = richtung*(m["punkte"]-t["linie"])
    norm = NormalDist()
    p = m.get("anteil",0)/100
    sigma = max(4,diff/norm.inv_cdf(p)) if 0<p<1 and p!=.5 else 6
    # Bei wenig Historie dominiert die bisherige Streuung.
    streu = ((8*sigma**2+sum(x*x for x in fehler))/(8+n))**.5
    streu = max(4,streu,pstdev(letzte)*m["punkte"]/m["minuten"])
    def chance(mu, sd):
        delta = norm.cdf(richtung*(mu-t["linie"])/sd)-norm.cdf(diff/sigma)
        return round(max(0,min(100,m["wert"]+40*delta)),3)
    return dict(korrektur=vergleich(t,archiv),minuten=minuten,start=100*start,punkte=punkte,n=n,pause=pause,
                knapp=schnitt([r for r in spiele if r[1]<=8]),
                klar=schnitt([r for r in spiele if r[1]>=15]),
                fehler=mean(map(abs,fehler)) if n else None,streu=streu,
                chancen=[chance(punkte,sigma),chance(m["punkte"],streu),chance(punkte,streu)])


def aktualisieren(h, jetzt, bisher=()):
    if not h.get("minutenBasis"):
        return False
    archiv = historie([t for t in [*bisher,*h["tipps"]] if not t.get("alt")])
    anders = False
    for t in h["tipps"]:
        if datetime.fromisoformat(t["zeit"]) <= jetzt:
            continue
        neu = prognose(t,h.get("minutenBasis",{}),archiv)
        if neu != t.get("minutenTest"):
            anders = True
            if neu:
                t["minutenTest"] = neu
            else:
                t.pop("minutenTest",None)
    return anders
