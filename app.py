"""Sucht Fussballspiele nach deinen Ueber-1,5-Tore-Vorgaben und erzeugt public/index.html."""
import html, json, os, re, time, unicodedata, urllib.error, urllib.parse, urllib.request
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


def suche():
    heute = datetime.now(timezone.utc)
    kommende = fd("/matches", dateFrom=heute.date().isoformat(),
                  dateTo=(heute + timedelta(days=TAGE_VORAUS + 1)).date().isoformat())["matches"]
    cache, treffer, geprueft = {}, [], 0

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
        a = form(team(heim["id"]), heim["id"], gast["id"])
        b = form(team(gast["id"]), gast["id"], heim["id"]) if a else None
        if not form_ok(a, b):
            continue
        d = h2h(fd(f'/matches/{m["id"]}/head2head', limit=10)["matches"])
        if d is None or d["schnitt"] < MIN_H2H_SCHNITT:
            continue
        treffer.append({"heim": heim["name"], "gast": gast["name"], "liga": m["competition"]["name"],
                        "anstoss": anstoss, "a": a, "b": b, "h2h": d, "quote": None})
        print("Treffer:", heim["name"], "-", gast["name"])
    return treffer, geprueft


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
    ueber = {}  # marketId -> outcomeId fuer "Ueber 1,5 Tore, ganzes Spiel"
    for m in op("markets"):
        if (m.get("sportId") == 10 and m.get("marketType") == "totals" and m.get("period") == "fulltime"
                and m.get("handicap") == 1.5 and not m.get("playerProp")):
            for o in m["outcomes"]:
                if o["outcomeName"].lower() == "over":
                    ueber[str(m["marketId"])] = str(o["outcomeId"])
    jetzt = datetime.now(timezone.utc)
    fixtures = op("fixtures", sportId=10, **{"from": jetzt.date().isoformat(),
                  "to": (jetzt + timedelta(days=min(TAGE_VORAUS + 1, 9))).date().isoformat()})
    for spiel in treffer:
        f = finde_fixture(spiel, fixtures)
        if not f:
            continue
        try:
            daten = op("odds", fixtureId=f["fixtureId"], bookmakers=BOOKMAKER)
            maerkte = daten["bookmakerOdds"][BOOKMAKER]["markets"]
        except (urllib.error.HTTPError, KeyError) as e:
            print("Keine Quote:", spiel["heim"], e)
            continue
        for mid, oid in ueber.items():
            p = maerkte.get(mid, {}).get("outcomes", {}).get(oid, {}).get("players", {}).get("0")
            if p and p.get("active", True):
                spiel["quote"] = p["price"]


def seite(treffer, geprueft, hinweis=""):
    e = html.escape
    z = lambda x: f"{x:.2f}".replace(".", ",")
    karten = []
    for s in sorted(treffer, key=lambda s: s["anstoss"]):
        if MIN_QUOTE and (s["quote"] is None or s["quote"] < MIN_QUOTE):
            continue
        teams = ""
        for name, f in ((s["heim"], s["a"]), (s["gast"], s["b"])):
            zeilen = "".join(f'<li>{x["datum"]}: {x["eigene"]}:{x["fremde"]} gegen {e(x["gegner"])}</li>'
                             for x in f["spiele"])
            teams += (f'<p><b>{e(name)}</b><br>Ø {z(f["schnitt"])} Tore · getroffen in '
                      f'{f["mit_tor"]}/{SPIELE}</p><ul>{zeilen}</ul>')
        duelle = "".join(f"<li>{e(x)}</li>" for x in s["h2h"]["spiele"])
        quote = z(s["quote"]) if s["quote"] else "–"
        karten.append(
            f'<article><small>{e(s["liga"])} · {s["anstoss"].astimezone(BERLIN):%d.%m. %H:%M}</small>'
            f'<h2>{e(s["heim"])} – {e(s["gast"])}</h2><p>Über 1,5 Tore: <b>{quote}</b> · '
            f'H2H Ø {z(s["h2h"]["schnitt"])} ({s["h2h"]["anzahl"]} Duelle)</p>'
            f'<details><summary>Statistiken</summary>{teams}<p><b>Direkte Duelle</b></p><ul>{duelle}</ul>'
            f'</details></article>')
    inhalt = "".join(karten) or "<p>Aktuell erfüllt kein Spiel alle Vorgaben.</p>"
    stand = datetime.now(BERLIN).strftime("%d.%m.%Y %H:%M")
    return f"""<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Über 1,5 Tore</title>
<style>:root{{color-scheme:light dark}}body{{font-family:system-ui,sans-serif;max-width:640px;margin:auto;padding:16px}}
article{{border:1px solid #8886;border-radius:12px;padding:14px;margin:12px 0}}h2{{font-size:1.1rem;margin:6px 0}}
ul{{padding-left:18px;font-size:.9rem}}summary{{cursor:pointer}}</style>
<h1>Über 1,5 Tore</h1><p><small>Stand {stand} · {len(karten)} Treffer aus {geprueft} Spielen {e(hinweis)}</small></p>
{inhalt}</html>"""


def main():
    treffer, geprueft = suche()
    hinweis = ""
    try:
        quoten(treffer)
    except Exception as err:  # Liste auch ohne Quoten anzeigen
        print("Quotenfehler:", type(err).__name__, getattr(err, "code", ""))
        hinweis = "· Quoten derzeit nicht abrufbar"
    os.makedirs("public", exist_ok=True)
    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(seite(treffer, geprueft, hinweis))


if __name__ == "__main__":
    main()
