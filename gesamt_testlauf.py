"""Einmalige Archivberechnung mit Cacheordner und TSV (UTC-Stand, Git-Commit).
Pro Datum D im Format JJJJ-MM-TT werden benötigt:
D.csv aus xtheredshirtx/fanduel-player-data, NBA/csv/NBA_players_game_log_2026-27_as_of_D.csv
D.json von https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=JJJJMMTT
D.txt als extrahierter, mit Leerzeichen verbundener Text (pypdf extract_text) aus
https://ak-static.cms.nba.com/referee/injury/Injury-Report_D_05_00PM.pdf
ID.json von https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/ID/competitions/ID/odds
Der normale Seitenaufbau verarbeitet nur das eingefrorene Archiv.
"""
from pathlib import Path
import csv
import json
import re
from datetime import datetime, timedelta
import nba
import nba_ruecktest
import gesamt


def ausfaelle(text,tag,namen,personen):
    datum=datetime.fromisoformat(tag)
    if not text.startswith(datum.strftime("Injury Report: %m/%d/%y 05:")) or text[30:32]!="PM":
        return None
    text=re.split(r"\d\d/\d\d/20\d\d",text)
    if len(text)<2:
        return None
    heute=text[1]
    if not all(name in heute for name in namen):
        return None
    status={}
    for i,name in enumerate(namen):
        block=heute.split(name,1)[1]
        block=re.split(r"[A-Z]{3}@[A-Z]{3}",block)[0].split(namen[0])[0]
        if "NOT YET SUBMITTED" in block.upper():
            return None
        team=nba.TEAMS[name.split()[-1]]
        norm=nba.norm(block)
        for pid,p in personen.items():
            teile=re.sub(r" (Jr\.?|Sr\.?|II|III|IV)$","",p["name"]).split()
            if p["team"]!=team or len(teile)<2:
                continue
            if any(nba.norm("".join(teile[j:])+suffix+"".join(teile[:j])+"Out") in norm
                   for j in range(1,len(teile)) for suffix in ("","Jr","Sr","II","III","IV")):
                status[pid]=["aus"]
    return status


def rechnen(pfad,staende,saison=None):
    tage={}
    for stand,sha in sorted(staende):
        tag=stand[:10]
        datei=saison or pfad/(tag+".csv")
        if not datei.exists():
            continue
        csvtext=datei.read_text("utf-8-sig")
        daten=nba_ruecktest.spiellog(csvtext,str(datetime.fromisoformat(tag).date()-timedelta(days=1)))
        for r in csv.DictReader(csvtext.splitlines()):
            key=r["ID"],r["Date"]
            if key in daten:
                daten[key].append("@" not in r["Opp"])
        assert max(k[1] for k in daten)<tag
        personen=nba.gruppen(daten)
        form=gesamt.teamform(daten)
        text=(pfad/(tag+".txt")).read_text("utf8")
        spiele=[]
        for e in json.loads((pfad/(tag+".json")).read_bytes())["events"]:
            start=datetime.fromisoformat(e["date"])
            if not e["status"]["type"]["completed"] or (not saison and start<=datetime.fromisoformat(stand)):
                continue
            ort=start.astimezone(nba.OST)
            assert str(ort.date())==tag
            teams=sorted(e["competitions"][0]["competitors"],key=lambda t:t["homeAway"]!="home")
            namen=[t["team"]["displayName"] for t in teams]
            kuerzel=[nba.TEAMS[name.split()[-1]] for name in namen]
            status=ausfaelle(text,tag,namen,personen) if (ort.hour,ort.minute)>(17,int(text[27:29])) else None
            odds=json.loads((pfad/(e["id"]+".json")).read_bytes())
            close=next((x.get("close") for x in odds["items"] if x["provider"]["name"]=="DraftKings"),None)
            if not close or not all(k in close for k in ("over","under","total")):
                continue
            linie=float(close["total"]["alternateDisplayValue"])
            preise=[float(close[k]["decimal"]) for k in ("over","under")]
            if min(preise)<=1 or linie<=0:
                continue
            l=dict(linie=linie)
            s=dict(zeit=e["date"],teams=kuerzel,linien=[l])
            m=gesamt.prognose(form,s,personen,status or {})
            if not m:
                continue
            einfach=sum(t["p"]+t["g"] for t in m["teams"])/2
            spiele.append(dict(id=e["id"],teams=kuerzel,zeit=e["date"],linie=linie,quoten=preise,
                modell=round(m["wert"],3),einfach=round(einfach,3),bericht=status is not None,
                fehlt=[name for t in m["teams"] for name in t["aus"]],
                varianten=l["varianten"],
                chancen=[round(l[k],5) for k in ("ueber","unter")],
                punkte=[int(t["score"]) for t in teams]))
        if spiele:
            tage[tag]=dict(quelle=sha,spiele=spiele,**({"stichtag":tag} if saison else {"stand":stand}))
    return tage


if __name__=="__main__":
    import sys
    pfad=Path(sys.argv[1])
    staende=[s.split() for s in Path(sys.argv[2]).read_text().splitlines()]
    # Optional: Vorjahressaison aus einer nach Datum abgeschnittenen Saisondatei.
    saison=Path(sys.argv[3]) if len(sys.argv)>3 else None
    result=rechnen(pfad,staende,saison)
    alle=[x for t in result.values() for x in t["spiele"]]
    print(len(result),len(alle),sum(x["bericht"] for x in alle),sum(bool(x["fehlt"]) for x in alle))
    assert len(alle)==len({x["id"] for x in alle})>0
    Path(sys.argv[4] if saison else "data/gesamt-test.json").write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf8")
