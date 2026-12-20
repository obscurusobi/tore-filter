"""Archiv von https://dunkapi.com/data/player-props"""
import os
import nba
import nba_ruecktest as test
from datetime import timezone
import json
from urllib.request import Request, urlopen
from pathlib import Path
from datetime import datetime, timedelta


def hole(tool, **params):
    global rest
    kosten = 0 if params.get("estimate_only") else 20 if tool == "get_player_props" else 2
    if rest < kosten:
        raise ValueError("Budget erreicht")
    rest -= kosten
    req = Request("https://mcp.dunkapi.com/v1/" + tool, json.dumps(params).encode(),
                  {"Content-Type": "application/json", "x-api-key": os.environ["DUNKAPI_KEY"]})
    with urlopen(req, timeout=50) as r:
        print(tool, r.headers.get("X-Credits-Used"), r.headers.get("X-Credits-Remaining"))
        if kosten:
            rest = min(rest, int(r.headers["X-Credits-Remaining"]) - reserve)
        return json.load(r)["data"]



DATEI = Path("data/dunk.json")
rest = 384
reserve = 60


def zeit(s):
    return datetime.fromisoformat(s)


def ausfaelle(bericht, spiel, personen):
    status = {}
    teams = set()
    for r in bericht["injuries"]:
        if str(r.get("game_id")) != spiel:
            continue
        team = nba.TEAMS[r["team"].split()[-1]]
        teams.add(team)
        if r["status"] == "Available":
            continue
        name = nba.norm(" ".join(reversed(r["name"].split(", "))))
        for pid, p in personen.items():
            if team == p["team"] and nba.norm(p["name"]) == name:
                status[pid] = ["aus" if r["status"] == "Out" else "fraglich", r["game_date"]]
    if len(teams) != 2:
        return None
    return dict(geprueft=bericht["report_at"], status=status)


def berechnen(spiel, daten, bericht, log, resultate):
    tag = spiel["date"]
    start = zeit(spiel["starts_at"])
    bis = str(datetime.fromisoformat(tag).date() - timedelta(days=1))
    personen = nba.gruppen(test.spiellog(log, bis))
    einsatz = ausfaelle(bericht, spiel["game_id"], personen)
    if not einsatz or zeit(einsatz["geprueft"]) >= start:
        return []
    buecher, zeiten = {}, {}
    for r in daten["props"]:
        markt = r["market"]
        dd = markt == "player_double_double"
        if not dd and markt != "player_points":
            continue
        if (str(r["game_id"]) != spiel["game_id"] or not r.get("captured_at")
                or zeit(r["captured_at"]) < zeit(bericht["report_at"])
                or r.get("is_pregame") is False or zeit(r["captured_at"]) >= start):
            continue
        buch = r["bookmaker"]
        gruppe = buecher.setdefault(buch, {}).setdefault(markt, [])
        for seite, name in (("over_odds","Yes" if dd else "Over"),("under_odds","No" if dd else "Under")):
            q = r.get(seite)
            if not q or abs(q) < 100:
                continue
            preis = round(1 + (q/100 if q > 0 else -100/q), 2)
            gruppe.append(dict(description=r["player_name"], price=preis, name=name, point=r["line"]))
            zeiten[nba.norm(r["player_name"]), markt, r["line"], buch] = r["captured_at"]
    event = dict(id="dunk-"+spiel["game_id"], commence_time=spiel["starts_at"],
                 home_team=spiel["home"]["name"], away_team=spiel["away"]["name"],
                 bookmakers=[dict(title=b, markets=[dict(key=k,outcomes=v) for k,v in m.items()])
                             for b,m in buecher.items()])
    tipps = list(nba.analysieren(event, personen, start-timedelta(minutes=1)))
    for t in tipps:
        markt = "player_double_double" if t["markt"]=="DD" else "player_points"
        t["erfasst"] = {b:zeiten[nba.norm(t["name"]),markt,t["linie"],b] for b in t["kurse"]}
        t["stand"] = max(t["erfasst"].values(), key=zeit)
        t["bericht"] = bericht["report_at"]
    h = dict(stand=bis, spieler=personen, tipps=tipps, einsatz=einsatz)
    fertig = test.rechnen(h, log, tag)
    nba.auswerten(fertig, resultate, start+timedelta(days=1))
    return [t for t in fertig if "wert" in t]


def speichern(h):
    DATEI.write_text(json.dumps(h, ensure_ascii=False, separators=(",",":")),encoding="utf8")


def main():
    h = json.loads(DATEI.read_text(encoding="utf8"))
    monat = datetime.now(timezone.utc).strftime("%Y-%m")
    if h["monat"] == monat:
        return
    resultate = nba.gruppen(test.spiellog(test.csv_archiv(
        "a736cbeee75084c5381e38da8c72cfdcc526ae77","2026-12-20"),"2026-12-19"))
    termine = [row.split() for row in Path("data/dunk-stand.tsv").read_text().splitlines()]
    versuche = 0
    for stand, commit in sorted(termine, key=lambda x:h["tage"].count(x[0][:10])):
        if rest < 24 or versuche >= 16:
            break
        tag = stand[:10]
        versuche += 1
        h["tage"].append(tag)
        try:
            spiele = hole("list_games", date=tag, limit=30)["games"]
            for s in sorted(spiele,key=lambda s:s["game_id"]):
                sid = s["game_id"]
                if sid in h["spiele"] or s["status"]!="final" or s["date"]!=tag:
                    continue
                start = zeit(s["starts_at"])
                at = start-timedelta(hours=1)
                if zeit(stand) >= at or rest < 22:
                    continue
                log = test.csv_archiv(commit,tag)
                # Vor einem kostenpflichtigen Abruf die 20 Einsätze prüfen.
                teams = {nba.TEAMS[s[x]["name"].split()[-1]] for x in ("home","away")}
                bis = str(datetime.fromisoformat(tag).date() - timedelta(days=1))
                personen = nba.gruppen(test.spiellog(log, bis))
                if not any(p["team"] in teams and len(p["tage"]) >= 20 and
                           all(r[1] == p["team"] for r in p["tage"][:20]) for p in personen.values()):
                    continue
                bericht = hole("get_injuries", at=at.isoformat())
                if not ausfaelle(bericht,sid,{}) or not at-timedelta(hours=3)<=zeit(bericht["report_at"])<=at:
                    break
                params = dict(game_id=sid,limit=2000,snapshot_type="closing")
                preis = hole("get_player_props", estimate_only=True, **params)
                if not 0 < preis["credits"] <= 20 or rest < 20:
                    break
                daten = hole("get_player_props", **params)
                h["spiele"][sid] = []
                if daten["rows_returned"] == daten["rows_available"]:
                    h["spiele"][sid] = berechnen(s,daten,bericht,log,resultate)
                print(tag,sid,len(h["spiele"][sid]),"Linien")
                break
        except Exception as e:
            print("::warning::",tag,type(e).__name__,getattr(e,"code",""))
            break
    h["monat"] = monat
    speichern(h)


if __name__=="__main__":
    main()
