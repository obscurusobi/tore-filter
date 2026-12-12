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
:root{--bg:#f3f5f4;--karte:#fff;--text:#14201a;--leise:#5f6f66;--linie:#dde5e0;--akzent:#0f7a45;--aus:#c8d0cb;--nein:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#0e1411;--karte:#172019;--text:#e8f0eb;--leise:#93a59a;--linie:#28352d;--akzent:#3ecf85;--aus:#3a463f;--nein:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,sans-serif}
main{max-width:680px;margin:auto;padding:20px 16px 40px}h1{margin:0;font-size:1.7rem}
.leise{color:var(--leise);font-size:.85rem}
nav{display:flex;gap:6px;margin:16px 0;background:var(--karte);border:1px solid var(--linie);border-radius:12px;padding:4px}
nav button{flex:1;padding:10px 4px;border:0;border-radius:9px;background:none;color:var(--leise);font:inherit;font-weight:600;cursor:pointer}
nav button[aria-pressed=true]{background:var(--akzent);color:var(--karte)}
.filter{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 8px}
input,select{flex:1 1 180px;min-width:0;padding:11px;border-radius:10px;border:1px solid var(--linie);background:var(--karte);color:var(--text);font-size:1rem}
h3{margin:22px 0 8px;font-size:.95rem;color:var(--leise)}
article,.box{background:var(--karte);border:1px solid var(--linie);border-radius:14px;padding:14px;margin-bottom:10px}
.kopf{display:flex;justify-content:space-between;gap:12px;align-items:center}
h2{margin:4px 0 0;font-size:1.05rem;line-height:1.45}
.quote{background:var(--akzent);color:var(--karte);border-radius:10px;padding:8px 12px;text-align:center;font-weight:700;font-size:1.25rem;white-space:nowrap}
.quote span{display:block;font-size:.65rem;font-weight:500}
.werte{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}
.werte div{border:1px solid var(--linie);border-radius:10px;padding:8px;text-align:center;font-weight:700}
.werte span{display:block;font-weight:400;font-size:.72rem;color:var(--leise);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.k25{border:1px dashed var(--akzent);border-radius:10px;padding:8px 10px;margin:0 0 12px;font-size:.88rem}
summary{cursor:pointer;color:var(--akzent);font-weight:600}
.punkte i{display:inline-block;width:12px;height:12px;border-radius:50%;background:var(--aus);margin-right:4px}
.punkte i.an{background:var(--akzent)}
ul{list-style:none;padding:0;margin:8px 0 16px;font-size:.88rem}
li{padding:5px 0;border-bottom:1px solid var(--linie)}
li.res{display:flex;gap:10px;align-items:center;padding:9px 0}
li.res .info{flex:1;min-width:0}li.res .erg{font-weight:700;font-size:1.1rem}
.mark{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;font-weight:700;color:var(--karte);flex:none}
.mark.ok{background:var(--akzent)}.mark.nein{background:var(--nein)}
.zeile{margin:14px 0}.zeile .name{display:flex;justify-content:space-between;gap:8px;font-size:.92rem}
.balken{height:10px;background:var(--linie);border-radius:6px;overflow:hidden;margin-top:5px}
.balken i{display:block;height:100%;background:var(--akzent);border-radius:6px}
.zeile .punkte{margin-top:6px}
"""

SKRIPT = """
const q=document.getElementById('suche'),l=document.getElementById('liga');
function filtern(){
  document.querySelectorAll('#t-aktuell article').forEach(a=>{
    a.hidden=!(a.dataset.text.includes(q.value.toLowerCase())&&(!l.value||a.dataset.liga===l.value));});
  document.querySelectorAll('#t-aktuell section').forEach(s=>{s.hidden=!s.querySelector('article:not([hidden])');});
}
q.addEventListener('input',filtern);l.addEventListener('change',filtern);
const tabs=document.querySelectorAll('.tab'),knoepfe=document.querySelectorAll('nav button');
function zeige(id){tabs.forEach(t=>t.hidden=t.id!=='t-'+id);
  knoepfe.forEach(b=>b.setAttribute('aria-pressed',b.dataset.tab===id));
  try{sessionStorage.setItem('tab',id)}catch(e){}}
knoepfe.forEach(b=>b.addEventListener('click',()=>zeige(b.dataset.tab)));
let start='aktuell';try{start=sessionStorage.getItem('tab')||start}catch(e){}
zeige(document.getElementById('t-'+start)?start:'aktuell');
"""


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
        extra = ""
        if s["kandidat25"]:
            q25 = z(s["quote25"]) if s["quote25"] else "–"
            extra = (f'<div class="k25"><b>Über 2,5 möglich</b> · Quote <b>{q25}</b><br>'
                     f'<span class="leise">Ø-Summe {z(s["summe"])} · H2H Ø {z(s["h2h"]["schnitt"])} · '
                     f'grobe Poisson-Schätzung {pr(s["p25"])}</span></div>')
        tage.setdefault(tagname(zeit), []).append(
            f'<article data-liga="{e(s["liga"])}" data-text="{e((s["heim"] + " " + s["gast"]).lower())}">'
            f'<div class="kopf"><div><div class="leise">{zeit:%H:%M} Uhr · {e(s["liga"])}</div>'
            f'<h2>{e(s["heim"])}<br>{e(s["gast"])}</h2></div>'
            f'<div class="quote"><span>Über 1,5</span>{quote}</div></div>'
            f'<div class="werte"><div><span>Ø {e(s["heim"])}</span>{z(s["a"]["schnitt"])}</div>'
            f'<div><span>Ø {e(s["gast"])}</span>{z(s["b"]["schnitt"])}</div>'
            f'<div><span>Ø H2H ({s["h2h"]["anzahl"]})</span>{z(s["h2h"]["schnitt"])}</div></div>{extra}'
            f'<details><summary>Statistiken</summary>{teams}<p><b>Direkte Duelle</b></p><ul>{duelle}</ul>'
            f'</details></article>')
        ligen.add(s["liga"])
        anzahl += 1
    aktuell = "".join(f"<section><h3>{t}</h3>{''.join(k)}</section>" for t, k in tage.items())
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
        breite = max(2, min(100, (rate - 0.5) / 0.5 * 100))
        return (f'<div class="zeile"><div class="name"><span>{name}</span><b>{text}</b></div>'
                f'<div class="balken"><i style="width:{breite:.0f}%"></i></div>{unter}</div>')

    top = sorted((t for t in h["teams"].values() if t["n"] >= MIN_SPIELE_RANKING),
                 key=lambda t: wilson(t["k"], t["n"]), reverse=True)[:15]
    teams_html = ""
    for t in top:
        reihe = "".join(f'<i class="{"an" if c == "1" else ""}"></i>' for c in reversed(t["serie"]))
        teams_html += zeile(f'{e(t["name"])} <span class="leise">· {e(t["liga"])}</span>', t["k"] / t["n"],
                            f'{pr(t["k"] / t["n"])} ({t["k"]}/{t["n"]})',
                            f'<div class="punkte" title="letzte 10 Spiele, rechts = neuestes">{reihe}</div>')
    teams_html = teams_html or "<p class='leise'>Noch keine Daten.</p>"
    lig = sorted(((nm, v) for nm, v in h["ligen"].items() if v["n"] >= MIN_SPIELE_LIGA),
                 key=lambda x: x[1]["k"] / x[1]["n"], reverse=True)
    ligen_html = "".join(zeile(e(nm), v["k"] / v["n"], f'{pr(v["k"] / v["n"])} · Ø {z(v["t"] / v["n"])} Tore',
                               f'<div class="leise">{v["n"]} Spiele</div>') for nm, v in lig)
    ligen_html = ligen_html or "<p class='leise'>Noch keine Daten.</p>"
    je_liga = defaultdict(lambda: [0, 0])
    for v in erledigt:
        je_liga[v["liga"]][0] += 1
        je_liga[v["liga"]][1] += sum(v["ergebnis"]) >= 2
    eigene = "".join(zeile(e(nm), k / m, f"{pr(k / m)} ({k}/{m})")
                     for nm, (m, k) in sorted(je_liga.items(), key=lambda x: x[1][1] / x[1][0], reverse=True))
    eigene = eigene or "<p class='leise'>Sobald die ersten Ergebnisse da sind, erscheint hier deine Trefferquote je Liga.</p>"
    auswertung = (
        '<div class="box"><h3 style="margin-top:0">Mannschaften: Spiele mit Über 1,5 Tore</h3>'
        f'<p class="leise">Anteil der letzten {FORM_RANKING} Spiele mit mindestens 2 Toren (beide Teams zusammen). '
        'Sortiert nach vorsichtigem Wert: wenige Spiele zählen weniger. Die Punkte zeigen die letzten 10 Spiele, '
        f'grün = Über 1,5. Skala beginnt bei 50 %.</p>{teams_html}</div>'
        '<div class="box"><h3 style="margin-top:0">Ligen: Anteil Spiele mit Über 1,5 Tore</h3>'
        f'<p class="leise">Letzte 12 Monate, Skala beginnt bei 50 %.</p>{ligen_html}</div>'
        f'<div class="box"><h3 style="margin-top:0">Deine Treffer je Liga</h3>{eigene}</div>')

    stand = datetime.now(BERLIN).strftime("%d.%m.%Y %H:%M")
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>Über 1,5 Tore</title>'
            f'<style>{STIL}</style></head><body><main><h1>⚽ Über 1,5 Tore</h1>'
            f'<div class="leise">Stand {stand} · {anzahl} Treffer aus {geprueft} Spielen {e(hinweis)}</div>'
            f'<nav><button data-tab="aktuell">Aktuell</button><button data-tab="ergebnisse">Ergebnisse</button>'
            f'<button data-tab="auswertung">Auswertung</button></nav>'
            f'<div class="tab" id="t-aktuell"><div class="filter"><input id="suche" type="search" '
            f'placeholder="Mannschaft suchen"><select id="liga"><option value="">Alle Ligen</option>{optionen}'
            f'</select></div>{aktuell}</div>'
            f'<div class="tab" id="t-ergebnisse">{ergebnisse_html}</div>'
            f'<div class="tab" id="t-auswertung">{auswertung}</div>'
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
