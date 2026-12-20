"""Einmalige Archivergänzung. Termine aus dem ESPN-Spielplan, Uhrzeit UTC."""
import dunk as d
import time

spiele = [
    ('401910120', '2026-12-17T00:00Z', 'Indiana Pacers', 'Golden State Warriors'),
    ('401910107', '2026-12-15T00:30Z', 'Boston Celtics', 'Washington Wizards'),
    ('401910102', '2026-12-14T00:00Z', 'San Antonio Spurs', 'LA Clippers'),
    ('401910095', '2026-12-13T02:00Z', 'Phoenix Suns', 'Minnesota Timberwolves'),
    ('401909456', '2026-12-12T01:00Z', 'Boston Celtics', 'San Antonio Spurs'),
    ('401937079', '2026-12-09T00:00Z', 'Atlanta Hawks', 'Boston Celtics'),
    ('401937097', '2026-12-06T22:00Z', 'Utah Jazz', 'Milwaukee Bucks'),
    ('401910074', '2026-12-02T04:00Z', 'Portland Trail Blazers', 'Minnesota Timberwolves'),
    ('401937109', '2026-12-11T00:00Z', 'Washington Wizards', 'Indiana Pacers'),
]


def main():
    h = d.json.loads(d.DATEI.read_text(encoding="utf8"))
    if h.get("zusatzDezember2") or d.datetime.now(d.timezone.utc).strftime("%Y-%m") != "2026-12":
        return
    d.reserve, d.rest = 0, 88
    resultate = d.nba.gruppen(d.test.spiellog(d.test.csv_archiv(
        "a736cbeee75084c5381e38da8c72cfdcc526ae77","2026-12-20"),"2026-12-19"))
    termine = {s[:10]:(s,k) for s,k in (r.split() for r in d.Path("data/dunk-stand.tsv").read_text().splitlines())}
    for sid, beginn, heim, gast in spiele:
        if d.rest < 22 or sid in h["spiele"]:
            continue
        start = d.zeit(beginn)
        tag = str(start.astimezone(d.nba.OST).date())
        stand, commit = termine[tag]
        at = start-d.timedelta(hours=1)
        if d.zeit(stand) >= at:
            continue
        spiel = dict(game_id=sid,date=tag,starts_at=beginn,home=dict(name=heim),away=dict(name=gast))
        try:
            log = d.test.csv_archiv(commit,tag)
            time.sleep(15)
            bericht = d.hole("get_injuries",at=at.isoformat())
            if not d.ausfaelle(bericht,sid,{}) or not at-d.timedelta(hours=3)<=d.zeit(bericht["report_at"])<=at:
                continue
            params = dict(game_id=sid,limit=2000,snapshot_type="closing")
            if d.rest < 20 or not 0 < d.hole("get_player_props", estimate_only=True, **params)["credits"] <= 20:
                break
            daten = d.hole("get_player_props", **params)
            h["spiele"][sid] = []
            if daten["rows_returned"] == daten["rows_available"]:
                h["spiele"][sid] = d.berechnen(spiel,daten,bericht,log,resultate)
            print(tag,sid,len(h["spiele"][sid]),"Linien")
        except Exception as e:
            print("::warning::",tag,type(e).__name__,getattr(e,"code",""))
            break
    h["zusatzDezember2"] = True
    d.speichern(h)


if __name__=="__main__":
    main()
