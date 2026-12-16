"""Sucht Fussballspiele nach deinen Ueber-1,5-Tore-Vorgaben, speichert sie samt Ergebnis
(data/history.json) und erzeugt public/index.html."""
import html, json, math, os, re, time, unicodedata, urllib.error, urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo

# ---------------- Einstellungen ----------------
TAGE_VORAUS = 4            # wie viele Tage im Voraus gesucht wird (max. 9)
SPIELE = 5                 # Formfenster ("letzte 5 Spiele")
MIN_SCHNITT_TEAM = 1.0     # eigene Tore pro Spiel je Mannschaft
MIN_SCHNITT_SUMME = 2.0    # beide Schnitte addiert
MIN_SPIELE_MIT_TOR = 4     # in so vielen der letzten Spiele selbst getroffen
MIN_H2H_SCHNITT = 2.0      # Tore gesamt pro direktem Duell
MIN_H2H_ANZAHL = 1         # so viele direkte Duelle muessen vorhanden sein
MIN_QUOTE = 0.0            # z.B. 1.20; 0 = keine Mindestquote
BOOKMAKER = "winamax.de"   # oder "winamax.fr"

# Ueber-2,5-Kandidaten: zusaetzlich zu allen Vorgaben oben
MIN_SUMME_25 = 3.5         # Summe der Torschnitte; Poisson-Schaetzung dafuer: ca. 68 % Ueber 2,5
MIN_H2H_25 = 3.0           # direkte Duelle im Schnitt mindestens so viele Tore

# Auswertung
FORM_RANKING = 20          # Spiele pro Mannschaft fuer die Rangliste
MIN_SPIELE_RANKING = 10    # weniger Spiele = Mannschaft wird nicht gerankt
MIN_SPIELE_LIGA = 30       # weniger Spiele = Liga wird nicht gerankt
HISTORIE = "data/history.json"
# -----------------------------------------------

FD = "https://api.football-data.org/v4"
OP = "https://api.oddspapi.io/v4"
BERLIN = ZoneInfo("Europe/Berlin")


def get(url, params=None, headers=None, pause=0.0):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "tore-filter/1.0", **(headers or {})})
    for versuch in range(3):
        time.sleep(pause)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or versuch == 2:
                raise
            time.sleep(60)


def fd(path, **params):
    # Gratis-Tarif: 10 Anfragen pro Minute
    return get(FD + path, params, {"X-Auth-Token": os.environ["FOOTBALL_DATA_KEY"]}, pause=6.5)


def op(path, **params):
    return get(f"{OP}/{path}", {**params, "apiKey": os.environ["ODDSPAPI_KEY"]}, pause=1.0)


def tore(m):
    """Tore nach 90 Minuten (ohne Verlaengerung/Elfmeterschiessen)."""
    s = m["score"].get("regularTime") or m["score"]["fullTime"]
    return s["home"], s["away"]


def beendet(matches):
    ok = [m for m in matches if m.get("status") == "FINISHED" and tore(m)[0] is not None]
    return sorted(ok, key=lambda m: m["utcDate"], reverse=True)


def form(matches, team_id, gegner_id):
    """Letzte Spiele eines Teams, direkte Duelle ausgenommen. None bei zu wenig Daten."""
    liste = []
    for m in beendet(matches):
        heim, gast = m["homeTeam"], m["awayTeam"]
        if gegner_id in (heim["id"], gast["id"]):
            continue
        h, g = tore(m)
        eigene, fremde = (h, g) if heim["id"] == team_id else (g, h)
        liste.append({"datum": m["utcDate"][:10], "eigene": eigene, "fremde": fremde,
                      "gegner": (gast if heim["id"] == team_id else heim)["name"]})
        if len(liste) == SPIELE:
            break
    if len(liste) < SPIELE:
        return None
    return {"spiele": liste, "schnitt": sum(x["eigene"] for x in liste) / SPIELE,
            "mit_tor": sum(x["eigene"] > 0 for x in liste)}


def form_ok(a, b):
    return (a is not None and b is not None
            and all(f["schnitt"] >= MIN_SCHNITT_TEAM and f["mit_tor"] >= MIN_SPIELE_MIT_TOR for f in (a, b))
            and a["schnitt"] + b["schnitt"] >= MIN_SCHNITT_SUMME)


def h2h(matches):
    liste = beendet(matches)
    if len(liste) < max(1, MIN_H2H_ANZAHL):
        return None
    return {"anzahl": len(liste), "schnitt": sum(sum(tore(m)) for m in liste) / len(liste),
            "spiele": [f'{m["utcDate"][:10]} {m["homeTeam"]["name"]} {tore(m)[0]}:{tore(m)[1]} '
                       f'{m["awayTeam"]["name"]}' for m in liste]}


def p_ueber(lam, linie):
    """Poisson-Wahrscheinlichkeit fuer 'mehr als linie' Tore bei erwarteten lam Toren."""
    return 1 - sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(int(linie) + 1))


def wilson(k, n, z=1.96):
    """Vorsichtige Untergrenze der Trefferquote: wenige Spiele zaehlen weniger."""
    if n == 0:
        return 0.0
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def suche():
    heute = datetime.now(timezone.utc)
    kommende = fd("/matches", dateFrom=heute.date().isoformat(),
                  dateTo=(heute + timedelta(days=TAGE_VORAUS + 1)).date().isoformat())["matches"]
    cache, namen, treffer, geprueft = {}, {}, [], 0

    def team(tid):
        if tid not in cache:
            cache[tid] = fd(f"/teams/{tid}/matches", status="FINISHED", limit=100,
                            dateFrom=(heute - timedelta(days=365)).date().isoformat(),
                            dateTo=(heute + timedelta(days=1)).date().isoformat())["matches"]
        return cache[tid]

    for m in kommende:
        heim, gast = m["homeTeam"], m["awayTeam"]
        anstoss = datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00"))
        if m["status"] not in ("SCHEDULED", "TIMED") or anstoss <= heute or not heim.get("id") or not gast.get("id"):
            continue
        geprueft += 1
        namen[heim["id"]], namen[gast["id"]] = heim["name"], gast["name"]
        a = form(team(heim["id"]), heim["id"], gast["id"])
        b = form(team(gast["id"]), gast["id"], heim["id"])
        if not form_ok(a, b):
            continue
        d = h2h(fd(f'/matches/{m["id"]}/head2head', limit=10)["matches"])
        if d is None or d["schnitt"] < MIN_H2H_SCHNITT:
            continue
        summe = a["schnitt"] + b["schnitt"]
        treffer.append({"id": m["id"], "heim": heim["name"], "gast": gast["name"],
                        "liga": m["competition"]["name"], "anstoss": anstoss, "a": a, "b": b, "h2h": d,
                        "summe": summe, "kandidat25": summe >= MIN_SUMME_25 and d["schnitt"] >= MIN_H2H_25,
                        "p25": p_ueber(summe, 2.5), "quote": None, "quote25": None})
        print("Treffer:", heim["name"], "-", gast["name"])
    return treffer, geprueft, cache, namen


# ---------------- Quoten ----------------
def norm(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    weg = {"fc", "cf", "afc", "sc", "ac", "as", "ssc", "sv", "vfb", "vfl", "tsg", "club", "calcio", "de", "1"}
    return " ".join(w for w in re.findall(r"[a-z0-9]+", s) if w not in weg)


def aehnlich(a, b):
    a, b = norm(a), norm(b)
    if a and b and (a in b or b in a):
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def finde_fixture(spiel, fixtures):
    """Gleiche Anstosszeit (+/- 15 Min.) und aehnliche Teamnamen."""
    best, wert = None, 0.6
    for f in fixtures:
        start = datetime.fromisoformat(f["startTime"].replace("Z", "+00:00"))
        if abs((start - spiel["anstoss"]).total_seconds()) > 900:
            continue
        w = min(aehnlich(spiel["heim"], f["participant1Name"]), aehnlich(spiel["gast"], f["participant2Name"]))
        if w > wert:
            best, wert = f, w
    return best


def quoten(treffer):
    if not treffer:
        return
    ids = {1.5: {}, 2.5: {}}  # Linie -> marketId -> outcomeId fuer "Ueber"
    for m in op("markets"):
        if (m.get("sportId") == 10 and m.get("marketType") == "totals" and m.get("period") == "fulltime"
                and m.get("handicap") in ids and not m.get("playerProp")):
            for o in m["outcomes"]:
                if o["outcomeName"].lower() == "over":
                    ids[m["handicap"]][str(m["marketId"])] = str(o["outcomeId"])
    jetzt = datetime.now(timezone.utc)
    fixtures = op("fixtures", sportId=10, **{"from": jetzt.date().isoformat(),
                  "to": (jetzt + timedelta(days=min(TAGE_VORAUS + 1, 9))).date().isoformat()})
    for spiel in treffer:
        f = finde_fixture(spiel, fixtures)
        if not f:
            continue
        try:  # ein Aufruf liefert alle Maerkte, Ueber 2,5 kostet also nichts extra
            daten = op("odds", fixtureId=f["fixtureId"], bookmakers=BOOKMAKER)
            maerkte = daten["bookmakerOdds"][BOOKMAKER]["markets"]
        except (urllib.error.HTTPError, KeyError) as e:
            print("Keine Quote:", spiel["heim"], e)
            continue
        for linie, feld in ((1.5, "quote"), (2.5, "quote25")):
            for mid, oid in ids[linie].items():
                p = maerkte.get(mid, {}).get("outcomes", {}).get(oid, {}).get("players", {}).get("0")
                if p and p.get("active", True):
                    spiel[feld] = p["price"]


# ---------------- Verlauf ----------------
def laden():
    try:
        with open(HISTORIE, encoding="utf-8") as f:
            h = json.load(f)
    except (OSError, ValueError):
        h = {}
    for k in ("spiele", "teams", "ligen"):
        h.setdefault(k, {})
    return h


def speichern(h):
    os.makedirs(os.path.dirname(HISTORIE) or ".", exist_ok=True)
    with open(HISTORIE, "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False, indent=1, sort_keys=True)


def merken(h, treffer):
    """Neue Treffer speichern; Spiele, die schon begonnen haben, bleiben unveraendert."""
    jetzt = datetime.now(timezone.utc)
    for s in treffer:
        alt = h["spiele"].get(str(s["id"]))
        if alt and datetime.fromisoformat(alt["anstoss"]) <= jetzt:
            continue
        h["spiele"][str(s["id"])] = {
            "liga": s["liga"], "heim": s["heim"], "gast": s["gast"], "anstoss": s["anstoss"].isoformat(),
            "summe": round(s["summe"], 2), "h2h": round(s["h2h"]["schnitt"], 2),
            "quote": s["quote"], "quote25": s["quote25"], "kandidat25": s["kandidat25"],
            "ergebnis": None}


def ergebnisse(h):
    """Ergebnisse fuer gespeicherte Spiele nachtragen (je 8 Tage ein Abruf)."""
    jetzt = datetime.now(timezone.utc)
    faellig = {k: v for k, v in h["spiele"].items() if v.get("ergebnis") is None and not v.get("ausgefallen")
               and datetime.fromisoformat(v["anstoss"]) + timedelta(hours=3) < jetzt}
    if not faellig:
        return
    tag = min(datetime.fromisoformat(v["anstoss"]) for v in faellig.values()).date()
    ende = jetzt.date()
    fertig = {}
    while tag <= ende:
        for m in fd("/matches", status="FINISHED", dateFrom=tag.isoformat(),
                    dateTo=(tag + timedelta(days=8)).isoformat())["matches"]:
            if tore(m)[0] is not None:
                fertig[str(m["id"])] = list(tore(m))
        tag += timedelta(days=8)
    for k, v in faellig.items():
        if k in fertig:
            v["ergebnis"] = fertig[k]
        elif datetime.fromisoformat(v["anstoss"]) + timedelta(days=14) < jetzt:
            v["ausgefallen"] = True


def statistik(cache, namen):
    """Trefferquote 'Ueber 1,5 Tore' je Mannschaft (letzte Spiele) und je Liga (12 Monate)."""
    heute = datetime.now(timezone.utc).date().isoformat()
    teams = {}
    for tid, matches in cache.items():
        letzte = beendet(matches)[:FORM_RANKING]
        if len(letzte) < MIN_SPIELE_RANKING:
            continue
        flags = [1 if sum(tore(m)) >= 2 else 0 for m in letzte]
        ligen = Counter(m["competition"]["name"] for m in letzte if m.get("competition"))
        teams[str(tid)] = {"name": namen.get(tid, str(tid)), "n": len(flags), "k": sum(flags),
                           "liga": ligen.most_common(1)[0][0] if ligen else "",
                           "serie": "".join(map(str, flags[:10])), "stand": heute}
    gesehen, z = set(), defaultdict(lambda: {"n": 0, "k": 0, "t": 0})
    for matches in cache.values():
        for m in beendet(matches):
            if m["id"] in gesehen or not m.get("competition"):
                continue
            gesehen.add(m["id"])
            e = z[m["competition"]["name"]]
            e["n"] += 1
            e["k"] += sum(tore(m)) >= 2
            e["t"] += sum(tore(m))
    return teams, dict(z)


# ---------------- Seite ----------------
STIL = """
:root{
 color-scheme:dark;--card:#090c14;--foreground:#e8e9e9;--muted-foreground:#9b9fa4;--border:#ffffff1a;
 --chart-1:#9fe4e9;--chart-2:#859bf1;--radius:8px;
 --font-mono:"SFMono-Regular",Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
body{margin:0;color:var(--foreground);font:14px/1.45 var(--font-mono);letter-spacing:-.4px}
.page{isolation:isolate;position:relative;padding:14px clamp(16px,3vw,44px) 15px;border-radius:var(--radius);
 background:radial-gradient(ellipse at 75% -22%,var(--haze,#48686b30),transparent 54%),var(--card)}
.page:before{content:"";position:absolute;inset:0;pointer-events:none;opacity:.035;z-index:-1;
 background-image:url("data:image/svg+xml,%3Csvg viewBox='0 0 170 170' width='170' height='170' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.82' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Cpath fill='%23fff' filter='url(%23n)' d='M0 0h170v170H0z'/%3E%3C/svg%3E")}
header,.row,.summary,.line,summary,.bar,.meta,footer{display:flex;align-items:center;justify-content:space-between;gap:8px}
header{padding-bottom:14px;border-bottom:1px solid var(--border)}
h1,h2,p{margin:0}h1{font-size:23px;letter-spacing:-1.55px;line-height:1.2}
h1 span,.hit{color:var(--tone)}
h2{font-size:15px;letter-spacing:-.6px}
button{color:inherit;cursor:pointer;background:none;font:inherit;letter-spacing:inherit;padding:0;border:none}
button:focus-visible,summary:focus-visible{outline:2px solid var(--tone);outline-offset:2px}
.switch{display:flex;align-items:center;color:var(--muted-foreground);font-size:13px;font-weight:600;letter-spacing:-.5px}
.switch button:hover,button[aria-pressed=true]{color:var(--foreground)}
nav.switch{isolation:isolate;position:relative;padding:4px;width:min(60%,372px);border-radius:24px;
 backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);background:linear-gradient(112deg,#eefcfe09,#eefcfe04);
 box-shadow:inset 0 1px 1px #efffff26,inset 0 -1px 1px #ffffff13,0 3px 12px #0002}
nav.switch button{flex:1;padding:7px 0}
nav.switch:before{position:absolute;content:"";inset:4px auto 4px 4px;border-radius:30px;width:calc((100% - 8px)/3);z-index:-1;
 transform:translateX(calc(100% * var(--i)));transition:transform .28s ease;
 background:linear-gradient(160deg,color-mix(in srgb,var(--chart-1) 20%,transparent),#d5faff0d 60%,#a2d8d721);
 box-shadow:inset 0 1px 1px #f4ffff70,inset 1px 0 2px #ddffff15,inset -1px -1px 1px #c5f8ff30,0 2px 6px #0006}
.meta{margin:16px 0 13px;color:var(--muted-foreground);font-size:13px}
.meta .switch{gap:20px}
.meta button{padding:5px 0;box-shadow:0 1px transparent}
.meta button[aria-pressed=true]{color:var(--tone);box-shadow:0 1px var(--tone)}
.summary{align-items:flex-end;justify-content:flex-start;gap:24px}
.big{font-size:clamp(39px,6.6vw,60px);font-weight:bold;letter-spacing:-.085em;line-height:1.1;margin-top:3px}
.big span{color:var(--tone);font-size:.7em}
small,footer{font-size:12px;color:var(--muted-foreground)}
.numbers{margin-bottom:4px;padding-left:22px;border-left:1px solid var(--border);line-height:1.6}
.numbers small{display:block}
.line{margin:26px 0 18px;font-size:13px}.line h2{font-size:14px}
output{color:var(--tone);font-size:13px;text-align:right}
.plot{margin:0 18px 0 46px;position:relative;height:172px}
.plot svg{display:block;overflow:visible;width:100%;height:140px}
.axis{position:absolute;transform:translateY(-50%);left:-47px;width:37px;text-align:right;color:var(--muted-foreground);font-size:11px}
.point{position:absolute;width:32px;height:32px;transform:translate(-50%,-50%);display:grid;place-items:center}
.point:after{content:"";border:1.5px solid var(--tone);border-radius:50%;background:var(--card);width:5px;height:5px}
.point[aria-pressed=true]:after,.point:hover:after{background:var(--tone);box-shadow:0 0 0 5px color-mix(in srgb,var(--tone) 17%,transparent)}
.week{position:absolute;transform:translateX(-50%);bottom:0;color:var(--muted-foreground);font-size:12px}
.week.on{color:var(--tone)}
.compare{display:grid;grid-template-columns:1fr 1fr;border-top:1px solid var(--border);margin-top:22px;padding-top:21px}
.compare section{padding-right:clamp(14px,3vw,40px);min-width:0}
.compare section+section{padding-right:0;padding-left:clamp(14px,3vw,40px);border-left:1px solid var(--border)}
.compare .row{margin-bottom:6px}
.legend{margin-top:15px;color:var(--muted-foreground);font-size:11px;line-height:1.5}
footer{border-top:1px solid var(--border);margin-top:23px;padding-top:14px;font-size:11px;gap:8px}
footer button{padding:3px 0;color:var(--muted-foreground)}
footer button[aria-pressed=true]{color:var(--muted-foreground)}
footer button:hover{color:white}
.flat nav.switch,.flat nav.switch:before{box-shadow:none;background:none;backdrop-filter:none}
.flat nav.switch button[aria-pressed=true]{color:var(--tone)}
.matches{padding-top:10px}
.matches>.row{padding-bottom:13px}
summary{list-style:none;padding:17px 0;cursor:pointer}
summary::-webkit-details-marker{display:none}
summary b{font-size:14px;white-space:nowrap;font-weight:500;color:var(--tone)}
summary b:after{content:"⌄";display:inline-block;width:12px;margin-left:12px;color:var(--muted-foreground)}
details[open] summary b:after{content:"⌃"}
details{border-top:1px solid var(--border)}
details .row{margin-bottom:13px;color:var(--muted-foreground);font-size:13px}
details .row b{color:var(--foreground);font-weight:500}
details:last-child{margin-bottom:-9px}
@media(min-width:1040px){
 body{font-size:16px}.page{padding-top:20px}.switch,.meta,.bar,output{font-size:15px}h2,.line h2{font-size:17px}small,.week,footer,.legend{font-size:13px}
 .overview{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);align-items:start;gap:4vw;margin:22px 0 10px}
 .compare{border:0;grid-template-columns:1fr;padding:0;margin:0}
 .compare section{padding-right:0}.compare section+section{padding:22px 0 0;border-left:0;border-top:1px solid var(--border);margin-top:26px}
 .line{margin:48px 0 30px}
 .plot{height:258px;--scale:1.6}.plot svg{height:224px}
}
@media(max-width:655px){
 .compare{grid-template-columns:1fr}
 .compare section{padding:0}.compare section+section{padding:19px 0 0;border-left:0;margin-top:20px;border-top:1px solid var(--border)}

}
@media(max-width:535px){
 header{display:block;padding-bottom:0;border:none}h1{font-size:21px;margin:0 0 13px}
 nav.switch{width:100%;max-width:none}.meta{margin:14px 0 17px;font-size:12px}
 .switch{font-size:12px}.meta .switch{gap:14px}
 .summary{gap:16px}.numbers{padding-left:15px;margin-bottom:1px;font-size:13px}.numbers small{font-size:11px}
 .line{margin-top:23px}.line h2,output{font-size:12px}
 .plot{margin-left:40px;margin-right:12px}.axis{left:-43px}.week{font-size:10px}
 summary{font-size:13px}summary b{font-size:12px}summary b:after{margin-left:6px}.point{width:28px}
}
@media(max-width:360px){.page{padding:12px}.meta .switch{gap:9px}.meta,.switch,output{font-size:11px}.numbers{padding-left:9px}.summary{gap:10px}.big{font-size:35px}}
@media(prefers-reduced-motion:reduce){nav.switch:before{transition:none}}



:root{--tone:var(--chart-1);--other:var(--chart-2)}
body{background:var(--card)}
.page{min-height:100svh;border-radius:0}
[hidden]{display:none!important}
.leise{font-size:12px;color:var(--muted-foreground)}
.filter{display:flex;gap:12px;flex-wrap:wrap;margin:15px 0}
input,select{flex:1 1 190px;min-width:0;background:var(--card);border:1px solid var(--border);padding:10px;color:inherit;font:inherit;border-radius:6px}
h3{margin:24px 0 10px;font-size:14px;color:var(--muted-foreground)}
ul{list-style:none;padding:0;margin:8px 0 18px}
li{padding:7px 0;border-bottom:1px solid var(--border)}
details p{margin:10px 0}
details ul{font-size:13px}
.teams,.info,.name span{min-width:0;overflow-wrap:anywhere}
.teams small{display:block;font-weight:400;margin-bottom:4px}
.quote{color:var(--tone);font-weight:bold;text-align:right;white-space:nowrap}
.quote small{display:block;font-weight:400}
.k25{color:var(--other);margin-bottom:14px}
.werte{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin:15px 0;gap:8px;font-size:17px}
.werte span{display:block;color:var(--muted-foreground);font-size:12px;overflow-wrap:anywhere}
.res,.name{display:flex;align-items:center;gap:10px}
.res{padding:13px 0}.info{flex:1}.erg{font-size:17px}
.ok,.zahlen{color:var(--tone)}.nein{color:#ef9c9c}
.zeile{margin:16px 0}.name{justify-content:space-between;font-size:13px}.name b{white-space:nowrap;font-weight:500}
.balken{margin:6px 0;height:5px;background:#ffffff14;border-radius:3px}
.balken i{display:block;background:var(--other);height:100%;border-radius:3px}
.punkte i{display:inline-block;width:8px;height:8px;background:#ffffff25;border-radius:50%;margin-right:5px}
.punkte i.an{background:var(--tone)}
.box{margin:24px 0;border-top:1px solid var(--border);padding-top:18px}
.box .leise,.compare p{margin:7px 0}
#stat25{--tone:var(--chart-2);--other:var(--chart-1)}
#t-auswertung:has(#stat15[hidden]) .meta{--tone:var(--chart-2)}
@media(min-width:1040px){
 .overview>section{position:sticky;top:24px}
 .spiele{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 40px;align-items:start}
 .leise,.name{font-size:14px}
}
@media(max-width:535px){.name{font-size:12px}.werte span,.leise{font-size:11px}.quote small{font-size:11px}}
@media(max-width:400px){.week{font-size:10px}.numbers small{max-width:112px}.line h2,output{font-size:11px}}
"""

SKRIPT = """
const q=document.getElementById('suche'),l=document.getElementById('liga');
function filtern(){
  document.querySelectorAll('#t-aktuell article').forEach(a=>{
    a.hidden=!(a.dataset.text.includes(q.value.toLowerCase())&&(!l.value||a.dataset.liga===l.value));});
  document.querySelectorAll('#t-aktuell section').forEach(s=>{s.hidden=!s.querySelector('article:not([hidden])');});
  document.getElementById('leer').hidden=!document.querySelector('#t-aktuell article') || !!document.querySelector('#t-aktuell article:not([hidden])');
}
q.addEventListener('input',filtern);l.addEventListener('change',filtern);
const tabs=document.querySelectorAll('.tab'),knoepfe=document.querySelectorAll('nav button');
function zeige(id){tabs.forEach(t=>t.hidden=t.id!=='t-'+id);
  document.querySelector('nav').style.setProperty('--i',[...knoepfe].findIndex(b=>b.dataset.tab===id));
  knoepfe.forEach(b=>b.setAttribute('aria-pressed',b.dataset.tab===id));
  try{sessionStorage.setItem('tab',id)}catch(e){}}
knoepfe.forEach(b=>b.addEventListener('click',()=>zeige(b.dataset.tab)));
let start='aktuell';try{start=sessionStorage.getItem('tab')||start}catch(e){}
zeige(document.getElementById('t-'+start)?start:'aktuell');

const glas=document.getElementById('glas');
glas.onclick=()=>{
  const aktiv=!document.querySelector('main').classList.toggle('flat');
  glas.setAttribute('aria-pressed',aktiv);
  glas.textContent=aktiv?'Glaseffekt an':'Glaseffekt aus';
};
const grenzen=document.querySelectorAll('[data-grenze]');
grenzen.forEach(b=>b.onclick=()=>{
  grenzen.forEach(g=>{
    g.setAttribute('aria-pressed',g===b);
    document.getElementById('stat'+g.dataset.grenze).hidden=g!==b;
  });
});
document.querySelectorAll('.verlauf').forEach(block=>{
  const punkte=block.querySelectorAll('.point');
  function markieren(p){
    block.querySelector('output').textContent=p.getAttribute('aria-label');
    punkte.forEach(b=>{
      b.setAttribute('aria-pressed',b===p);
      b.nextElementSibling.classList.toggle('on',b===p);
    });
  }
  punkte.forEach(b=>{b.onclick=b.onfocus=b.onmouseenter=()=>markieren(b)});
  if(punkte.length) markieren(punkte[punkte.length-1]);
});
"""


def wochenverlauf(spiele, grenze, heute):
    """Acht Kalenderwochen in Berliner Zeit. Lücken trennen die Linien."""
    start = heute - timedelta(days=heute.weekday() + 49)
    wochen = [[0, 0] for _ in range(8)]
    for spiel in spiele:
        tag = datetime.fromisoformat(spiel["anstoss"]).astimezone(BERLIN).date()
        if start <= tag <= heute:
            w = wochen[(tag - start).days // 7]
            w[0] += sum(spiel["ergebnis"]) >= grenze
            w[1] += 1
    n = sum(w[1] for w in wochen)
    k = sum(w[0] for w in wochen)
    if not n:
        return '<p class="leise">In den letzten acht Wochen liegen noch keine Endstände für diese Auswahl vor.</p>'
    quote = f"{100*k/n:.1f}".replace(".", ",")
    unten = 50 if all(2*a >= b for a, b in wochen) else 0
    linien, punkte = [], []
    vorher = None
    for i, (treffer, anzahl) in enumerate(wochen):
        tag = start + timedelta(weeks=i)
        links = f"left:{100*i/7:.3f}%"
        if anzahl:
            wert = 100 * treffer / anzahl
            y = 140 * (100 - wert) / (100 - unten)
            ort = f"{60*i} {y:.2f}"
            if vorher:
                linien.append(f"M{vorher} L{ort}")
            vorher = ort
            text = f"{tag:%d.%m.} · {treffer}/{anzahl} · {wert:.0f} %"
            punkte.append(f'<button class="point" aria-label="{text}" style="{links};top:calc({y:.2f}px * var(--scale,1))"></button>')
        else:
            vorher = None
        punkte.append(f'<span class="week" style="{links}">KW{tag:%V}</span>')
    achse = "".join(f'<span class="axis" style="top:calc({i*70}px * var(--scale,1))">{a} %</span>'
                    for i, a in enumerate([100, (100+unten)//2, unten]))
    return (f'<div class="summary"><div><h2>Trefferquote</h2><div class="big">{quote}<span> %</span></div></div>'
            f'<div class="numbers">{k} Treffer<small>bei {n} {"Spiel" if n == 1 else "Spielen"}</small></div></div>'
            '<div class="verlauf"><div class="line"><h2>Wochenverlauf</h2><output aria-live="polite"></output></div>'
            '<div class="plot"><svg viewBox="0 0 420 140" preserveAspectRatio="none" aria-hidden="true">'
            '<path d="M0 0H420 M0 70H420 M0 140H420" stroke="#ffffff22" stroke-dasharray="3 5"/>'
            f'<path d="{" ".join(linien)}" stroke="var(--tone)" stroke-width="1.8" vector-effect="non-scaling-stroke" fill="none"/>'
            f'</svg>{achse}{"".join(punkte)}</div></div>'
            '<p class="legend">Kalenderwochen · Lücken bei fehlenden Ergebnissen</p>')


def seite(treffer, geprueft, hinweis, h):
    e = html.escape
    z = lambda x: f"{x:.2f}".replace(".", ",")
    pr = lambda x: f"{x * 100:.0f} %"
    wochentage = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    tagname = lambda dt: f"{wochentage[dt.weekday()]}, {dt:%d.%m.}"

    # --- Reiter 1: Aktuell
    tage, ligen, anzahl = {}, set(), 0
    for s in sorted(treffer, key=lambda s: s["anstoss"]):
        if MIN_QUOTE and (s["quote"] is None or s["quote"] < MIN_QUOTE):
            continue
        zeit = s["anstoss"].astimezone(BERLIN)
        teams = ""
        for name, f in ((s["heim"], s["a"]), (s["gast"], s["b"])):
            punkte = "".join(f'<i class="{"an" if x["eigene"] else ""}"></i>' for x in f["spiele"])
            zeilen = "".join(f'<li>{x["datum"][8:]}.{x["datum"][5:7]}. · <b>{x["eigene"]}:{x["fremde"]}</b> '
                             f'gegen {e(x["gegner"])}</li>' for x in f["spiele"])
            teams += (f'<p><b>{e(name)}</b><br><span class="punkte">{punkte}</span> '
                      f'<span class="leise">getroffen in {f["mit_tor"]}/{SPIELE}</span></p><ul>{zeilen}</ul>')
        duelle = "".join(f"<li>{e(x)}</li>" for x in s["h2h"]["spiele"])
        quote = z(s["quote"]) if s["quote"] else "–"
        kennzeichen = ' <small class="zahlen">Auch Über 2,5</small>' if s["kandidat25"] else ""
        extra = ""
        if s["kandidat25"]:
            q25 = z(s["quote25"]) if s["quote25"] else "–"
            extra = (f'<div class="k25"><b>Über 2,5 möglich</b> · Quote <b>{q25}</b><br>'
                     f'<span class="leise">Ø-Summe {z(s["summe"])} · H2H Ø {z(s["h2h"]["schnitt"])} · '
                     f'grobe Poisson-Schätzung {pr(s["p25"])}</span></div>')
        tage.setdefault(tagname(zeit), []).append(
            f'<article data-liga="{e(s["liga"])}" data-text="{e((s["heim"] + " " + s["gast"]).lower())}">'
            f'<details><summary><span class="teams"><small>{zeit:%H:%M} Uhr · {e(s["liga"])}</small>'
            f'{e(s["heim"])} – {e(s["gast"])}{kennzeichen}</span>'
            f'<b class="quote"><small>Über 1,5</small>{quote}</b></summary>'
            f'<div class="werte"><div><span>Ø {e(s["heim"])}</span>{z(s["a"]["schnitt"])}</div>'
            f'<div><span>Ø {e(s["gast"])}</span>{z(s["b"]["schnitt"])}</div>'
            f'<div><span>Ø H2H ({s["h2h"]["anzahl"]})</span>{z(s["h2h"]["schnitt"])}</div></div>{extra}'
            f'{teams}<p><b>Direkte Duelle</b></p><ul>{duelle}</ul>'
            f'</details></article>')
        ligen.add(s["liga"])
        anzahl += 1
    aktuell = "".join(f"<section><h3>{t}</h3><div class=spiele>{''.join(k)}</div></section>" for t, k in tage.items())
    aktuell = aktuell or "<p>Aktuell erfüllt kein Spiel alle Vorgaben.</p>"
    optionen = "".join(f"<option>{e(x)}</option>" for x in sorted(ligen))

    # --- Reiter 2: Ergebnisse
    erledigt = [v for v in h["spiele"].values() if v.get("ergebnis")]
    offen = sum(1 for v in h["spiele"].values() if not v.get("ergebnis") and not v.get("ausgefallen"))
    n = len(erledigt)
    k15 = sum(sum(v["ergebnis"]) >= 2 for v in erledigt)
    kand = [v for v in erledigt if v.get("kandidat25")]
    k25 = sum(sum(v["ergebnis"]) >= 3 for v in kand)
    quote15 = pr(k15 / n) if n else "–"
    quote25 = f"{k25}/{len(kand)}" if kand else "–"
    kacheln = (f'<div class="werte"><div><span>Ausgewertet</span>{n}</div>'
               f'<div><span>Über 1,5 getroffen</span>{quote15}</div>'
               f'<div><span>Über-2,5-Kandidaten</span>{quote25}</div></div>')
    tage_e = {}
    for v in sorted(erledigt, key=lambda v: v["anstoss"], reverse=True):
        zeit = datetime.fromisoformat(v["anstoss"]).astimezone(BERLIN)
        summe = sum(v["ergebnis"])
        ok = summe >= 2
        info = e(v["liga"]) + (f" · Quote {z(v['quote'])}" if v.get("quote") else "")
        if v.get("kandidat25"):
            info += f" · Über 2,5 {'✓' if summe >= 3 else '✗'}"
        tage_e.setdefault(tagname(zeit), []).append(
            f'<li class="res"><span class="mark {"ok" if ok else "nein"}" title="Über 1,5 {"ja" if ok else "nein"}">'
            f'{"✓" if ok else "✗"}</span><div class="info"><b>{e(v["heim"])} – {e(v["gast"])}</b><br>'
            f'<span class="leise">{info}</span></div><div class="erg">{v["ergebnis"][0]}:{v["ergebnis"][1]}</div></li>')
    liste = "".join(f'<h3>{t}</h3><ul>{"".join(r)}</ul>' for t, r in tage_e.items())
    if not liste:
        liste = ("<p class='leise'>Noch keine Ergebnisse. Gefundene Spiele werden gespeichert und beim nächsten "
                 "Lauf nach dem Abpfiff hier eingetragen.</p>")
    ergebnisse_html = kacheln + (f'<p class="leise">Noch offen: {offen} Spiele</p>' if offen else "") + liste

    # --- Reiter 3: Auswertung
    def zeile(name, rate, text, unter=""):
        breite = 100 * rate
        return (f'<div class="zeile"><div class="name"><span>{name}</span><b>{text}</b></div>'
                f'<div class="balken"><i style="width:{breite:.0f}%"></i></div>{unter}</div>')

    top = sorted((t for t in h["teams"].values() if t["n"] >= MIN_SPIELE_RANKING),
                 key=lambda t: wilson(t["k"], t["n"]), reverse=True)[:15]
    teams_html = ""
    for t in top:
        reihe = "".join(f'<i class="{"an" if c == "1" else ""}"></i>' for c in t["serie"])
        teams_html += zeile(f'{e(t["name"])} <span class="leise">· {e(t["liga"])}</span>', t["k"] / t["n"],
                            f'{pr(t["k"] / t["n"])} ({t["k"]}/{t["n"]})',
                            f'<div class="punkte" title="letzte 10 Spiele, links = neuestes">{reihe}</div>')
    teams_html = teams_html or "<p class='leise'>Noch keine Daten.</p>"
    lig = sorted(((nm, v) for nm, v in h["ligen"].items() if v["n"] >= MIN_SPIELE_LIGA),
                 key=lambda x: x[1]["k"] / x[1]["n"], reverse=True)
    ligen_html = "".join(zeile(e(nm), v["k"] / v["n"], f'{pr(v["k"] / v["n"])} · Ø {z(v["t"] / v["n"])} Tore',
                               f'<div class="leise">{v["n"]} Spiele</div>') for nm, v in lig)
    ligen_html = ligen_html or "<p class='leise'>Noch keine Daten.</p>"
    def eigene_statistik(auswahl, grenze):
        je_liga = defaultdict(lambda: [0, 0])
        for v in auswahl:
            je_liga[v["liga"]][0] += 1
            je_liga[v["liga"]][1] += sum(v["ergebnis"]) >= grenze
        eigene = "".join(zeile(e(nm), k / m, f"{pr(k / m)} ({k}/{m})")
                         for nm, (m, k) in sorted(je_liga.items(), key=lambda x: x[1][1] / x[1][0], reverse=True))
        verlauf = wochenverlauf(auswahl, grenze, jetzt.date())
        return (verlauf + '<div class="box"><h2>Deine Treffer je Liga</h2>'
                '<p class="leise">Gesamter Verlauf</p>' + (eigene or 'Noch keine Ergebnisse.') + '</div>')

    jetzt = datetime.now(BERLIN)
    auswertung = (
        '<div class="meta">Letzte 8 Wochen<div class="switch">'
        '<button data-grenze="15" aria-pressed="true">Über 1,5</button>'
        '<button data-grenze="25" aria-pressed="false">Über 2,5</button></div></div>'
        '<div class="overview"><section>'
        f'<div id="stat15">{eigene_statistik(erledigt, 2)}</div>'
        f'<div id="stat25" hidden>{eigene_statistik(kand, 3)}<small>Nur Über-2,5-Kandidaten</small></div></section>'
        '<div class="compare"><section><h2>Ligen · Über 1,5</h2>'
        f'<p class="leise">Letzte 12 Monate · Skala 0–100 %</p>{ligen_html}</section>'
        '<section><h2>Teamform · Über 1,5</h2>'
        f'<p class="leise">Bis zu {FORM_RANKING} Spiele je Team. Gezählt werden die Tore beider Mannschaften. '
        'Die Rangfolge berücksichtigt die Anzahl der Spiele. Die Punkte zeigen die letzten 10 Spiele, '
        f'neuestes links. <span class="hit">●</span> Mindestens zwei Tore.</p>{teams_html}</section></div></div>')

    stand = jetzt.strftime("%d.%m.%Y %H:%M")
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>Torefilter · Fußball in Zahlen</title>'
            f'<style>{STIL}</style></head><body><main class="page"><header><h1>Torefilter<span>.</span></h1>'
            f'<nav class="switch" aria-label="Ansicht"><button data-tab="aktuell">Aktuell</button>'
            f'<button data-tab="ergebnisse">Ergebnisse</button><button data-tab="auswertung">Auswertung</button></nav></header>'
            f'<div class="tab" id="t-aktuell"><div class="filter"><input id="suche" type="search" '
            f'aria-label="Mannschaft suchen" placeholder="Mannschaft suchen"><select id="liga" aria-label="Liga">'
            f'<option value="">Alle Ligen</option>{optionen}</select></div>'
            f'<p class="leise">{anzahl} Treffer aus {geprueft} Spielen {e(hinweis)}</p>'
            f'<p hidden id="leer">Keine Spiele für diese Suche.</p>{aktuell}</div>'
            f'<div class="tab" hidden id="t-ergebnisse">{ergebnisse_html}</div>'
            f'<div class="tab" hidden id="t-auswertung">{auswertung}</div>'
            f'<footer>Stand {stand}<button id="glas" aria-pressed="true">Glaseffekt an</button></footer>'
            f'</main><script>{SKRIPT}</script></body></html>')


def main():
    h = laden()
    try:
        ergebnisse(h)
    except Exception as err:  # alte Ergebnisse duerfen den Lauf nicht verhindern
        print("Ergebnisse nicht abrufbar:", type(err).__name__, getattr(err, "code", ""))
    speichern(h)
    treffer, geprueft, cache, namen = suche()
    hinweis = ""
    try:
        quoten(treffer)
    except Exception as err:  # Liste auch ohne Quoten anzeigen
        print("Quotenfehler:", type(err).__name__, getattr(err, "code", ""))
        hinweis = "· Quoten derzeit nicht abrufbar"
    merken(h, treffer)
    teams, ligen = statistik(cache, namen)
    h["teams"].update(teams)
    for name, v in ligen.items():
        if v["n"] >= h["ligen"].get(name, {"n": 0})["n"]:
            h["ligen"][name] = v
    speichern(h)
    os.makedirs("public", exist_ok=True)
    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(seite(treffer, geprueft, hinweis, h))


if __name__ == "__main__":
    main()
