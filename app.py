"""Sucht Fussballspiele nach deinen Ueber-1,5-Tore-Vorgaben, speichert sie samt Ergebnis
(data/history.json) und erzeugt public/index.html."""
import html, json, math, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo

import backtest
import quotenanalyse
import tore25
import aussenseiter
import torverlauf
import wettkonto
import vorsprung
import optimierung
import paralleltest
import kombis
import filterlogik
import filteransicht
import fussballtest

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

# Eigene Obergrenzen inklusive Märkte und Spielplan. Zähler ab Einführung, je UTC-Kalendermonat.
OP_PRO_LAUF = 22
OP_PRO_MONAT = 220

# Ueber-2,5-Kandidaten: zusaetzlich zu allen Vorgaben oben
MIN_SUMME_25 = 3.5         # Summe der Torschnitte; Poisson-Schaetzung dafuer: ca. 68 % Ueber 2,5
MIN_H2H_25 = 3.0           # direkte Duelle im Schnitt mindestens so viele Tore
MIN_GEGENTORE_TEST = 1.0   # je Team, nur für den parallelen Über-2,5-Test
MIN_GEGENTORE_TEST_15 = 1.6  # je Team, nur für den parallelen Über-1,5-Test

# Mannschaftstore: Ø eigene Tore, Spiele mit 2+ Toren, Ø Gegentore des Gegners,
# Spiele des Gegners mit 2+ Gegentoren. Die strengste passende Stufe zählt einmal.
TEAMREGELN = {"Streng": (2.5, 5, 1.8, 4), "Standard": (2.0, 4, 1.4, 3)}
# Unter: maximaler Ø gesamt, eigene Tore, Gegentore, Mindestzahl unter der Linie, maximaler H2H-Ø
UNTERREGELN = {3.5: (2.8, 1.5, 1.5, 4, 3.0),
               2.5: (2.2, 1.2, 1.2, 4, 2.5),
               1.5: (1.6, 0.8, 0.8, 4, 2.0)}

# Auswertung
FORM_RANKING = 20          # Spiele pro Mannschaft fuer die Rangliste
MIN_SPIELE_RANKING = 10    # weniger Spiele = Mannschaft wird nicht gerankt
MIN_SPIELE_LIGA = 30       # weniger Spiele = Liga wird nicht gerankt
HISTORIE = "data/history.json"
# -----------------------------------------------

FD = "https://api.football-data.org/v4"
OP = "https://api.oddspapi.io/v4"
BERLIN = ZoneInfo("Europe/Berlin")


FD_AUFRUFE = Counter()


def get(url, params=None, headers=None, pause=0.0, versuche=3):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "tore-filter/1.0", **(headers or {})})
    for versuch in range(versuche):
        time.sleep(pause)
        if url.startswith(FD + "/"):
            FD_AUFRUFE["gesamt"] += 1
            FD_AUFRUFE["wiederholt"] += int(versuch > 0)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if versuch + 1 == versuche or (e.code != 429 and not 500 <= e.code < 600):
                raise
            time.sleep(60 if e.code == 429 else 5 * (versuch + 1))
        except OSError:
            if versuch + 1 == versuche:
                raise
            time.sleep(5 * (versuch + 1))


def fd(path, **params):
    # Gratis-Tarif: 10 Anfragen pro Minute
    return get(FD + path, params, {"X-Auth-Token": os.environ["FOOTBALL_DATA_KEY"]}, pause=6.5)


def op(path, **params):
    return get(f"{OP}/{path}", {**params, "apiKey": os.environ["ODDSPAPI_KEY"]}, pause=1.0, versuche=1)


def tore(m):
    """Tore nach 90 Minuten (ohne Verlaengerung/Elfmeterschiessen)."""
    s = m["score"].get("regularTime") or m["score"]["fullTime"]
    return s["home"], s["away"]


def beendet(matches):
    ok = [m for m in matches if m.get("status") == "FINISHED" and tore(m)[0] is not None]
    return sorted(ok, key=lambda m: m["utcDate"], reverse=True)


def form(matches, team_id, gegner_id, zuhause=None):
    """Letzte Spiele eines Teams, direkte Duelle ausgenommen. None bei zu wenig Daten."""
    liste = []
    for m in beendet(matches):
        heim, gast = m["homeTeam"], m["awayTeam"]
        if zuhause is not None and (heim["id"] == team_id) != zuhause:
            continue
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


def auswahl(a, b, d, vorpruefung=None):
    """Gemeinsame Entscheidung für die Live-Suche und den historischen Test."""
    teams, linien = vorpruefung if vorpruefung is not None else filterlogik.pruefen(a, b, TEAMREGELN, UNTERREGELN)
    tipps = dict(teams)
    if d:
        for grenze in linien:
            if d["schnitt"] <= UNTERREGELN[grenze][-1]:
                tipps[str(grenze)] = "Unter"
    ueber = bool(d and d["schnitt"] >= MIN_H2H_SCHNITT and form_ok(a, b))
    kandidat = ueber and a["schnitt"] + b["schnitt"] >= MIN_SUMME_25 and d["schnitt"] >= MIN_H2H_25
    return ueber, kandidat, tipps


def kalibriert25(p):
    modell, _ = tore25.archiv(form, h2h, auswahl, p_ueber)
    return tore25.anwenden(p, modell)


def ruecktest():
    gruppen = backtest.berechnen(backtest.laden(), form, h2h, auswahl)
    return backtest.ansicht(gruppen)


def suche(schatten=None):
    heute = datetime.now(timezone.utc)
    kommende = fd("/matches", dateFrom=heute.date().isoformat(),
                  dateTo=(heute + timedelta(days=TAGE_VORAUS + 1)).date().isoformat())["matches"]
    cache, namen, treffer, geprueft = {}, {}, [], 0
    weitere = []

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
        teams, linien = filterlogik.pruefen(a, b, TEAMREGELN, UNTERREGELN)
        ueber = form_ok(a, b)
        testteam, testunter = paralleltest.vorpruefung(a, b) if schatten is not None else (False, False)
        if not (teams or linien or ueber or testteam or testunter):
            continue
        d = None
        if linien or ueber or testunter:
            try:
                d = h2h(fd(f'/matches/{m["id"]}/head2head', limit=10)["matches"])
            except (OSError, ValueError, KeyError) as err:
                print("Direkte Duelle nicht abrufbar:", m["id"], type(err).__name__)
        basis = {"id": m["id"], "heim": heim["name"], "gast": gast["name"],
                 "liga": m["competition"]["name"], "anstoss": anstoss, "a": a, "b": b, "h2h": d}
        if schatten is not None:
            paralleltest.erfassen(schatten, basis)
        ueber, kandidat, tipps = auswahl(a, b, d, (teams, linien))
        if tipps:
            ort = {"heim": form(team(heim["id"]), heim["id"], gast["id"], True),
                   "gast": form(team(gast["id"]), gast["id"], heim["id"], False)}
            weitere.append({**basis, "tipps": tipps, "ort": ort})
        if ueber:
            summe = a["schnitt"] + b["schnitt"]
            p25 = p_ueber(summe, 2.5)
            prognose = quotenanalyse.modell(team(heim["id"]), team(gast["id"]), heim["id"], gast["id"],
                                             beendet, tore, p_ueber)
            treffer.append({**basis, "summe": summe, "modell": prognose,
                            "kandidat25": kandidat,
                            "p25": p25, "p25_neu": kalibriert25(p25) if kandidat else None, "quote": None, "quote25": None})
            print("Treffer:", heim["name"], "-", gast["name"])
    print("Zusatzfilter | Spiele:", len(weitere), "| Tipps:", dict(Counter(
        k for s in weitere for k in s["tipps"].keys())))
    return treffer, geprueft, cache, namen, weitere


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
    zeitgleich = 0
    for f in fixtures:
        start = datetime.fromisoformat(f["startTime"].replace("Z", "+00:00"))
        if abs((start - spiel["anstoss"]).total_seconds()) > 900:
            continue
        zeitgleich += 1
        w = min(aehnlich(spiel["heim"], f["participant1Name"]), aehnlich(spiel["gast"], f["participant2Name"]))
        if w > wert:
            best, wert = f, w
    return best, zeitgleich


def preiszeit(wert, abruf):
    """Nur nachvollziehbare Zeitpunkte mit Zeitzone übernehmen."""
    if not isinstance(wert, str):
        return None
    try:
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        if zeit.tzinfo and zeit <= abruf:
            return zeit.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        pass
    return None


def lies_quote(maerkte, ids, abruf):
    """Liefert den Preis oder den Grund, warum die Quote fehlt."""
    grund = "Markt fehlt bei " + BOOKMAKER if ids else "Markt fehlt im OddsPapi-Katalog"
    preis = quelle = None
    for mid, oid in ids.items():
        if mid not in maerkte:
            continue
        p = maerkte[mid].get("outcomes", {}).get(oid, {}).get("players", {}).get("0")
        if not p:
            grund = "Über-Option fehlt"
        elif not p.get("active", True):
            grund = "Quote inaktiv"
        elif type(p.get("price")) not in (int, float) or not math.isfinite(p["price"]) or p["price"] <= 1:
            grund = "Preis fehlt oder ist ungültig"
        else:
            preis = p["price"]
            quelle = dict(markt=mid, auswahl=oid, anbieter=BOOKMAKER, abruf=abruf.isoformat(),
                          anbieterzeit=preiszeit(p.get("bookmakerChangedAt"), abruf),
                          oddspapizeit=preiszeit(p.get("changedAt"), abruf))
    return preis, quelle, grund if preis is None else ""


def quoten(treffer, h, heimtest=()):
    """Jeder versuchte OddsPapi-Abruf zählt, auch bei HTTP-Fehlern."""
    monat = datetime.now(timezone.utc).strftime("%Y-%m")
    verlauf = h.setdefault("oddspapi", {})
    verbraucht = verlauf.get(monat, 0)
    limit = max(0, min(OP_PRO_LAUF, OP_PRO_MONAT - verbraucht))
    aufrufe = Counter()

    def abruf(pfad, **params):
        if sum(aufrufe.values()) >= limit:
            raise RuntimeError("Lokales Anfragelimit erreicht")
        aufrufe[pfad] += 1
        verlauf[monat] = verbraucht + sum(aufrufe.values())
        return op(pfad, **params)

    zugeordnet = 0
    schritt = "Märkte"
    try:
        if not treffer and not heimtest:
            return ""
        if limit < 3:
            print("OddsPapi-Limit | Budget reicht nicht für Märkte, Spielplan und eine Quote.")
            return "· Quotenlimit erreicht"
        ids = {1.5: {}, 2.5: {}}
        unter = {1.5: {}, 2.5: {}}
        sieg, preise = {}, {}
        for m in abruf("markets"):
            if (m.get("sportId") == 10 and m.get("marketType") == "1x2" and m.get("period") == "fulltime"
                    and not m.get("handicap") and not m.get("playerProp")):
                for o in m["outcomes"]:
                    if o["outcomeName"] == "1":
                        sieg[str(m["marketId"])] = str(o["outcomeId"])
            if (m.get("sportId") == 10 and m.get("marketType") == "totals" and m.get("period") == "fulltime"
                    and m.get("handicap") in ids and not m.get("playerProp")):
                for o in m["outcomes"]:
                    if o["outcomeName"].lower() == "under":
                        unter[m["handicap"]][str(m["marketId"])] = str(o["outcomeId"])
                    if o["outcomeName"].lower() == "over":
                        ids[m["handicap"]][str(m["marketId"])] = str(o["outcomeId"])
        print(f"OddsPapi-Märkte | Über 1,5: {len(ids[1.5])} | Über 2,5: {len(ids[2.5])}")
        if not any(ids.values()) and not (heimtest and sieg):
            print("Keine passenden Märkte gefunden. Weitere Quotenabrufe entfallen.")
            raise ValueError("Keine passenden Märkte")

        schritt = "Spielplan"
        jetzt = datetime.now(timezone.utc)
        fixtures = abruf("fixtures", sportId=10, **{"from": jetzt.date().isoformat(),
                      "to": (jetzt + timedelta(days=min(TAGE_VORAUS + 1, 9))).date().isoformat()})
        print(f"OddsPapi-Spielplan | {len(fixtures)} Spiele geliefert")
        uebersprungen = 0
        for spiel in sorted(treffer, key=lambda s: s["anstoss"]):
            paar = f'{spiel["heim"]} – {spiel["gast"]}'
            schritt = "Zuordnung"
            f, zeitgleich = finde_fixture(spiel, fixtures)
            if not f:
                grund = (f"{zeitgleich} Spiele im Zeitfenster, Teamnamen zu verschieden"
                         if zeitgleich else "Kein Anstoß innerhalb von 15 Minuten")
                print(f"Keine Zuordnung | {paar} | {grund}")
                continue
            if not f.get("fixtureId"):
                print(f"Keine Zuordnung | {paar} | Spiel-ID fehlt")
                continue
            spiel["fixtureId"] = f["fixtureId"]
            zugeordnet += 1
            if sum(aufrufe.values()) >= limit:
                print(f"Quotenlimit | {paar} | Kein weiterer Abruf")
                uebersprungen += 1
                continue
            schritt = "Quoten"
            try:
                daten = abruf("odds", fixtureId=f["fixtureId"], bookmakers=BOOKMAKER)
                zeit = datetime.now(timezone.utc)
                if str(daten.get("fixtureId", f["fixtureId"])) != str(f["fixtureId"]) or zeit >= spiel["anstoss"]:
                    print(f"Keine Quote | {paar} | Spiel-ID oder Anstoß prüfen")
                    continue
                anbieter = daten["bookmakerOdds"].get(BOOKMAKER)
                if not anbieter:
                    print(f"Keine Quote | {paar} | {BOOKMAKER} fehlt")
                    continue
                preise[f["fixtureId"]] = (anbieter["markets"], zeit)
                for linie, feld in ((1.5, "quote"), (2.5, "quote25")):
                    spiel[feld], quelle, grund = lies_quote(anbieter["markets"], ids[linie], zeit)
                    if quelle:
                        mid = quelle["markt"]
                        if mid in unter[linie]:
                            spiel[feld + "_unter"] = lies_quote(anbieter["markets"], {mid: unter[linie][mid]}, zeit)[0]
                        spiel[feld + "_quelle"] = dict(quelle, fixtureId=f["fixtureId"], linie=linie)
                    if grund:
                        print(f"Keine Quote | {paar} | Über {str(linie).replace('.', ',')} | {grund}")
            except urllib.error.HTTPError as err:
                print(f"Keine Quote | {paar} | HTTP {err.code}")
                if err.code in (401, 403, 429):
                    raise  # Bei fehlendem Zugriff oder erschöpftem Limit keine weiteren Abrufe
            except (KeyError, TypeError, AttributeError, ValueError, OSError) as err:
                print(f"Keine Quote | {paar} | {type(err).__name__}")
        # Nur freie Plätze im bestehenden Budget nutzen. Über-Tipps haben Vorrang.
        if len(sieg) == 1 and BOOKMAKER == "winamax.de":
            for x in heimtest:
                start = wettkonto.zeit(x["zeit"])
                passend = [f for f in fixtures if f.get("fixtureId") and f.get("statusId") == 0
                           and wettkonto.zeit(f["startTime"]) == start
                           and aehnlich(x["heim"].replace("Köln", "Cologne"), f["participant1Name"]) > .6
                           and aehnlich(x["gast"], f["participant2Name"]) > .6]
                if len(passend) != 1:
                    continue
                fid = passend[0]["fixtureId"]
                if fid not in preise:
                    if sum(aufrufe.values()) >= limit or datetime.now(timezone.utc) >= start:
                        continue
                    schritt = "Heimtest"
                    try:
                        daten = abruf("odds", fixtureId=fid, bookmakers=BOOKMAKER)
                    except urllib.error.HTTPError as err:
                        if err.code in (401, 403, 429):
                            break
                        continue
                    if daten.get("fixtureId") != fid:
                        continue
                    preise[fid] = (daten["bookmakerOdds"].get(BOOKMAKER, {}).get("markets", {}),
                                   datetime.now(timezone.utc))
                maerkte, zeit = preise[fid]
                preis, quelle, _ = lies_quote(maerkte, sieg, zeit)
                if preis and zeit < start:
                    x.update(quote=preis, preiszeit=zeit.isoformat(), fixtureId=fid, quelle=quelle)
        return f"· Quotenlimit erreicht ({uebersprungen} Spiele ohne Abruf)" if uebersprungen else ""
    except Exception:
        print(f"Quotenabruf abgebrochen | Schritt: {schritt}")
        raise
    finally:
        # Auch bei Abbruch den Zwischenstand melden, niemals URLs oder Schlüssel ausgeben.
        print(f"OddsPapi | Versuche: {sum(aufrufe.values())}/{OP_PRO_LAUF} | "
              f"Märkte: {aufrufe['markets']} | Spielplan: {aufrufe['fixtures']} | Quoten: {aufrufe['odds']} | "
              f"lokal erfasst {monat}: {verlauf.get(monat, 0)}/{OP_PRO_MONAT}")
        q15 = sum(s["quote"] is not None for s in treffer)
        q25 = sum(s["quote25"] is not None for s in treffer)
        kandidaten = [s for s in treffer if s["kandidat25"]]
        mit_quote = sum(s["quote25"] is not None for s in kandidaten)
        print(f"Quotenbilanz {BOOKMAKER} | Treffer: {len(treffer)} | Zugeordnet: {zugeordnet} | "
              f"Über 1,5: {q15} | Über 2,5: {q25} | Über-2,5-Kandidaten mit Quote: {mit_quote}/{len(kandidaten)}")


# ---------------- Verlauf ----------------
def laden():
    try:
        with open(HISTORIE, encoding="utf-8") as f:
            h = json.load(f)
    except FileNotFoundError:
        h = {}
    for k in ("spiele", "teams", "ligen"):
        h.setdefault(k, {})
    return h


def speichern(h):
    os.makedirs(os.path.dirname(HISTORIE) or ".", exist_ok=True)
    with open(HISTORIE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(HISTORIE + ".tmp", HISTORIE)


def gegentortest(s, grenze=MIN_GEGENTORE_TEST):
    """Die Form enthält bereits die letzten fünf Spiele ohne direkte Duelle."""
    werte = []
    for team in ("a", "b"):
        spiele = s[team]["spiele"]
        if len(spiele) != SPIELE or any(m.get("fremde") is None for m in spiele):
            return None
        werte.append(sum(m["fremde"] for m in spiele) / SPIELE)
    return {"heim": werte[0], "gast": werte[1], "passt": min(werte) >= grenze}


def merken(h, treffer):
    """Neue Treffer speichern; Spiele, die schon begonnen haben, bleiben unveraendert."""
    jetzt = datetime.now(timezone.utc)
    for s in treffer:
        alt = h["spiele"].get(str(s["id"]))
        if s["anstoss"] <= jetzt:
            continue
        if alt and (alt.get("ergebnis") is not None or datetime.fromisoformat(alt["anstoss"]) <= jetzt):
            continue
        # Bereits gemeldete Preise im Archiv erhalten. Die Live-Seite zeigt nur frische Quoten.
        alt = alt or {}
        stand = jetzt.isoformat()
        statistik = {"stand": stand, "heim": s["a"], "gast": s["b"],
                     "direkte_duelle": s["h2h"], "p25": s["p25"], "p25_neu": s.get("p25_neu")}
        eintrag = {
            "liga": s["liga"], "heim": s["heim"], "gast": s["gast"], "anstoss": s["anstoss"].isoformat(),
            "summe": round(s["summe"], 2), "h2h": round(s["h2h"]["schnitt"], 2),
            "kandidat25": s["kandidat25"], "statistik": statistik, "ergebnis": None}
        eintrag["fixtureId"] = s.get("fixtureId", alt.get("fixtureId"))
        tipps = eintrag["erste_tipps"] = alt.get("erste_tipps", {}).copy()
        for feld in ("quote", "quote25"):
            frisch = s[feld] is not None
            eintrag[feld] = s[feld] if frisch else alt.get(feld)
            quelle = s.get(feld + "_quelle") if frisch else alt.get(feld + "_quelle")
            eintrag[feld + "_quelle"] = quelle
            eintrag[feld + "_stand"] = ((quelle or {}).get("abruf", stand) if frisch
                                        else alt.get(feld + "_stand"))
            # Nur der erste beobachtete Tipp zählt, auch wenn damals der Preis fehlte.
            if feld not in tipps and (feld == "quote" or s["kandidat25"]):
                bestand = bool(alt) and (feld == "quote" or alt.get("kandidat25"))
                tipps[feld] = (dict(zeit=None, preis=alt.get(feld), quelle=None, altbestand=True)
                               if bestand else dict(zeit=stand, preis=s[feld], quelle=quelle if frisch else None,
                                                    modell_v1=s.get("modell", {}).get(feld),
                                                    unter=s.get(feld+"_unter"),
                                                    p25=s["p25"] if feld=="quote25" else None,
                                                    p25_neu=s.get("p25_neu") if feld=="quote25" else None,
                                                    anstoss=eintrag["anstoss"], fixtureId=s.get("fixtureId")))
                if not bestand:
                    grenze = MIN_GEGENTORE_TEST_15 if feld == "quote" else MIN_GEGENTORE_TEST
                    tipps[feld]["gegentortest"] = gegentortest(s, grenze)
            erster = tipps.get(feld, {})
            if (frisch and quelle and erster.get("preis") and erster.get("fixtureId")
                    and erster["fixtureId"] == s.get("fixtureId")
                    and erster.get("anstoss") == eintrag["anstoss"]
                    and erster.get("zeit") != stand and erster.get("quelle")
                    and erster["quelle"].get("anbieter") == quelle.get("anbieter")
                    and erster["quelle"].get("abruf", "") < quelle.get("abruf", "")):
                s[feld+"_erstpreis"] = erster["preis"]
        h["spiele"][str(s["id"])] = eintrag


def offene_spiele(h, jetzt, kurz=False):
    """Häufige Prüfungen nur am Spieltag. Die Hauptläufe holen Nachmeldungen nach."""
    for name in ("spiele", "filterspiele", "paralleltest"):
        for key, spiel in h.get(name, {}).items():
            if spiel.get("ergebnis") is not None or spiel.get("ausgefallen"):
                continue
            alter = jetzt - datetime.fromisoformat(spiel["anstoss"])
            if alter >= timedelta(minutes=100) and (not kurz or alter < timedelta(hours=12)):
                yield key, spiel


def ergebnisse(h, kurz=False, jetzt=None):
    """Nur abgeschlossene Partien übernehmen, je acht Tage ein gemeinsamer Abruf."""
    jetzt = jetzt or datetime.now(timezone.utc)
    faellig = list(offene_spiele(h, jetzt, kurz))
    if not faellig:
        return 0
    tage = {datetime.fromisoformat(v["anstoss"]).astimezone(timezone.utc).date() for _, v in faellig}
    fertig = {}
    while tage:
        tag = min(tage)
        ende = min(tag + timedelta(days=8), jetzt.date() + timedelta(days=1))
        for m in fd("/matches", status="FINISHED", dateFrom=tag.isoformat(),
                    dateTo=ende.isoformat())["matches"]:
            if m.get("status", "FINISHED") != "FINISHED":
                continue
            score = m.get("score") or {}
            if score.get("duration") in ("EXTRA_TIME", "PENALTY_SHOOTOUT") and not score.get("regularTime"):
                continue
            if not (score.get("regularTime") or score.get("fullTime")):
                continue
            stand = tore(m)
            if all(type(x) is int and x >= 0 for x in stand):
                fertig[str(m["id"])] = list(stand)
        tage = {t for t in tage if t >= ende}
    neu = set()
    for k, v in faellig:
        if k in fertig:
            v["ergebnis"] = fertig[k]
            neu.add(k)
        elif datetime.fromisoformat(v["anstoss"]) + timedelta(days=14) < jetzt:
            v["ausgefallen"] = True
    return len(neu)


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
/* Eigene Rückmeldung beim Antippen, Tastaturfokus bleibt sichtbar. */
button,summary{-webkit-tap-highlight-color:transparent;touch-action:manipulation}
.switch button{border-radius:24px;transition:color .18s ease,background-color .15s ease}
.switch button:active,summary:active{background-color:#9fe4e912}
button:focus-visible,summary:focus-visible{outline:2px solid var(--tone);outline-offset:2px}
.switch{display:flex;align-items:center;color:var(--muted-foreground);font-size:13px;font-weight:600;letter-spacing:-.5px}
.switch button:hover,button[aria-pressed=true]{color:var(--foreground)}
nav.switch{isolation:isolate;position:relative;padding:4px;width:min(67%,470px);border-radius:24px;
 backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);background:linear-gradient(112deg,#eefcfe09,#eefcfe04);
 box-shadow:inset 0 1px 1px #efffff26,inset 0 -1px 1px #ffffff13,0 3px 12px #0002}
nav.switch button{flex:1;padding:7px 0}
nav.switch:before{position:absolute;content:"";inset:4px auto 4px 4px;border-radius:30px;width:calc((100% - 8px)/4);z-index:-1;
 transform:translateX(calc(100% * var(--i)));transition:transform .29s cubic-bezier(.22,.7,.25,1);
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
 summary{font-size:13px}summary b{font-size:12px}summary b:after{margin-left:6px}
}
@media(max-width:360px){.page{padding:12px}.meta .switch{gap:9px}.meta,.switch,output{font-size:11px}.numbers{padding-left:9px}.summary{gap:10px}.big{font-size:35px}}
@keyframes tabwechsel{
 from{opacity:.55;transform:translateX(calc(var(--richtung) * var(--weg,6px)))}
 to{opacity:1;transform:translateX(0)}
}
.tab.wechsel:not([hidden]){animation:tabwechsel .25s cubic-bezier(.22,.7,.25,1)}
@media(min-width:900px){
 html{scrollbar-gutter:stable}
 .tab.wechsel:not([hidden]){--weg:12px;animation-duration:.30s}
}
.ruhig .tab.wechsel{animation:none}
.ruhig nav.switch:before,.ruhig .switch button{transition:none}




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
 .overview>section{min-width:0}
 .spiele{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 40px;align-items:start}
 .leise,.name{font-size:14px}
}
@media(max-width:535px){.name{font-size:12px}.werte span,.leise{font-size:11px}.quote small{font-size:11px}}
@media(max-width:400px){.week{font-size:10px}.numbers small{max-width:112px}.line h2,output{font-size:11px}}
/* Die Treffer behalten während der ganzen Bewegung ihre Höhe. */
.chart{
  position:relative;display:grid;grid-template-columns:repeat(8,minmax(0,1fr));
  height:max(340px,var(--minimum));margin:40px 0 54px 48px;isolation:isolate;
}
.raster{position:absolute;left:0;right:0;border-top:1px dashed #d1e4ff1b;pointer-events:none}
.raster:nth-child(5){border-top-style:solid}
.raster span{position:absolute;right:calc(100% + 12px);transform:translateY(-50%);white-space:nowrap;font-size:11px;color:#8f9bae}
.saeule{position:relative;--breite:60%;--anteil:100%;--glas:1;--form:0;--licht:0}
.stab{
  position:absolute;bottom:0;left:50%;transform:translateX(-50%);height:var(--hoehe);min-height:6px;width:var(--breite);
  transition:filter .38s ease,opacity .38s ease;
}
.stab:before,.stab:after{content:"";position:absolute;bottom:0;left:0;right:0;height:100%;border-radius:14px 14px 7px 7px;pointer-events:none}
.stab:before{
  opacity:var(--glas);background:linear-gradient(180deg,#526178,#354357);
  box-shadow:inset 0 1px 1px #e4faff6b,inset 1px 0 1px #bbdeff35,inset -1px 0 1px #bbdeff21;
}
.stab:after{
  height:var(--anteil);opacity:var(--glas);
  background:linear-gradient(180deg,color-mix(in srgb,#6b86ac,var(--tone) var(--mischung,0%)),color-mix(in srgb,#23344e,var(--ton2) var(--mischung,0%)));
  border-radius:var(--radius-oben,14px) var(--radius-oben,14px) 7px 7px;
  box-shadow:inset 0 1px 1px #f1faff75,inset 1px 0 1px #c5e1ff29,inset -1px 0 1px #bbdeff21;
}
.stab b,.kw{position:absolute;left:50%;transform:translateX(-50%);white-space:nowrap}
.stab b{bottom:calc(100% + 8px);color:#c3d2e7;font-size:13px;font-weight:500;transition:color .25s}
.kw{top:calc(100% + 10px);color:#a6b0bd;font-size:12px;transition:color .28s,opacity .28s}
.chart.fokus .saeule:not(.aktiv) .stab{filter:blur(11px);opacity:.48}
.chart.fokus .saeule:not(.aktiv) .kw{opacity:.42}
.saeule.aktiv{z-index:3}
.aktiv .stab{pointer-events:none}
.aktiv .kw,.aktiv .stab b{color:var(--tone);font-weight:bold}
.stapel{position:absolute;inset:0 6%;display:grid;grid-template-rows:repeat(var(--anzahl),minmax(0,1fr));pointer-events:none}
.aktiv .stapel{pointer-events:auto}
.stapel button{position:relative;min-height:0;touch-action:manipulation;border-radius:20px;isolation:isolate}
.stapel button:before,.stapel button:after{
 content:"";position:absolute;inset:var(--spalt,0px) 6%;border-radius:var(--rund,0px);pointer-events:none;
}
.stapel button:before{
 opacity:var(--sicht,0);background:linear-gradient(180deg,#647286,#3d485b);
 box-shadow:inset 0 1px 1px #ffffff38;transition:transform .23s ease;
}
.stapel button.ja:before{background:linear-gradient(165deg,var(--tone),var(--ton2))}
.stapel button:after{
 opacity:0;transform:scale(.97);background:linear-gradient(165deg,#fff,#a9bace);
 box-shadow:inset 0 1px 2px #fff,0 0 0 2px #0e1626,0 4px 10px #0009,0 0 15px #acdafa52;
 transition:transform .3s cubic-bezier(.2,.8,.25,1.08),opacity .19s ease;
}
.stapel button.ja:after{background:linear-gradient(155deg,#efffff,var(--tone) 70%)}
.stapel button.auswahl{z-index:2}
.aktiv .stapel button.auswahl:after{opacity:1;transform:scale(1.32,var(--zoom,1.18))}
.aktiv .stapel button:has(+.auswahl):before{transform:translateY(-2px)}
.aktiv .stapel button.auswahl+button:before{transform:translateY(2px)}
.bereich{position:relative;--ton2:color-mix(in srgb,var(--tone) 56%,#23578e)}
.spielkarte:not([hidden]){animation:ein .24s ease-out backwards}
@keyframes ein{from{opacity:0;transform:translateY(4px) scale(.96)}}

@media(max-width:510px){

 .chart{height:max(320px,var(--minimum));margin:34px 0 46px 34px}
 .stab b,.kw{font-size:10px}.raster span{right:calc(100% + 6px);font-size:10px}.kw span{display:none}
 .stapel{inset:0 1%}.chart.fokus .saeule:not(.aktiv) .stab{filter:blur(8px)}
 .saeule{--breite:67%}
}
.ruhig .chart *,.ruhig .chart *:before,.ruhig .chart *:after,.ruhig .spielkarte{animation:none!important;transition:none!important} #bewegung{font:inherit;color:var(--tone);padding:5px 0}
.spielkarte{position:absolute;z-index:5;max-width:100%;padding:10px 15px;border-radius:15px;background:linear-gradient(125deg,#d4fdff15,#95baff05),#101823ce;backdrop-filter:blur(19px);-webkit-backdrop-filter:blur(19px);box-shadow:inset 0 1px 1px #ffffff57,inset 0 0 0 1px #cdeeff22,0 8px 26px #0006;font-size:13px;pointer-events:none}
.spielkarte.offen{width:292px;padding:14px 16px;pointer-events:auto}
.spielkarte b{color:var(--tone);font-size:16px}
.spielkarte .paar{display:flex;justify-content:space-between;align-items:center;margin:5px 0}
.spielkarte .kopf,.spielkarte .fuss,.hilfe{font-size:11px;color:#b9c3cf;display:flex;align-items:center;justify-content:space-between;gap:6px}
.spielkarte .fuss{margin-top:10px;padding-top:10px;border-top:1px solid var(--border)}
.spielkarte .kopf button{font-size:20px;width:28px;height:28px}
.hilfe{flex-wrap:wrap;color:var(--muted-foreground)}.hilfe i{color:var(--tone);font-style:normal}
@media(max-width:580px){.hilfe{font-size:10px}}


.leer .kw{opacity:.55}
.leer:before{content:"–";position:absolute;bottom:2px;left:50%;transform:translateX(-50%);color:var(--muted-foreground)}
.spielkarte{overflow-wrap:anywhere}
.spielkarte .paar{gap:8px}
.spielkarte .kopf button{flex:none}
.stapel button:focus-visible{outline-offset:0}
.stapel button.auswahl:after{transform-origin:center}
.stapel button:before,.stapel button:after{pointer-events:none}
.verlauf .line{margin:23px 0 0}
.einheiten{display:flex;border-radius:20px;padding:3px;background:#ffffff09;box-shadow:inset 0 1px 1px #efffff26}
.einheiten button{border-radius:18px;padding:6px 12px;color:var(--muted-foreground);font-size:12px}
.einheiten [aria-pressed=true]{color:var(--foreground);background:#d9ffff12;box-shadow:inset 0 1px 1px #efffff38}
.flat .einheiten,.flat .einheiten button,.flat .spielkarte{background:var(--card);box-shadow:none;backdrop-filter:none}
.flat .spielkarte{border:1px solid var(--border)}
.flat .einheiten [aria-pressed=true]{color:var(--tone)}
footer{flex-wrap:wrap}
@media(max-width:535px){.einheiten button{padding:6px 8px;font-size:11px}.verlauf .line h2{font-size:12px}}
.day-pills{display:flex;gap:7px;flex-wrap:wrap;margin:14px 0 6px}
.day-pills button{min-height:40px;padding:6px 11px;border-radius:999px;font-size:12px;font-weight:600;color:var(--muted-foreground);border:1px solid var(--border);background:linear-gradient(120deg,#eefcfe08,#eefcfe03);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);transition:all .16s ease}
.day-pills button:hover{color:var(--foreground);border-color:#ffffff33}
.day-pills button[aria-pressed=true]{color:var(--foreground);border-color:#9fe4e966;background:linear-gradient(160deg,#9fe4e926,#859bf116);box-shadow:inset 0 1px 1px #ffffff30}
.day-pills button span{color:var(--tone);margin-left:4px;font-weight:500}
.flat .day-pills button{background:var(--card);box-shadow:none;backdrop-filter:none;-webkit-backdrop-filter:none}
.flat .day-pills button[aria-pressed=true]{color:var(--tone);border-color:var(--tone)}
#t-aktuell section{margin-top:24px}
#t-aktuell .day-head{display:flex;align-items:center;gap:10px;margin-bottom:4px}
#t-aktuell .day-title{font-size:13px;font-weight:700;color:var(--tone);white-space:nowrap}
#t-aktuell .day-head:after{content:"";flex:1;height:1px;background:linear-gradient(90deg,#9fe4e945,transparent)}
#t-aktuell .day-badge{font-size:11px;color:var(--muted-foreground);white-space:nowrap}
#t-aktuell .spiele details:first-child{border-top:none}
"""

SKRIPT = """
const q=document.getElementById('suche'),l=document.getElementById('liga'),tagKnoepfe=document.querySelectorAll('#day-pills button');
let aktiverTag='',tippart='ueber';
function filtern(){
  const zahlen={'':0};
  document.querySelectorAll('#t-aktuell article').forEach(a=>{
    const passt=(a.dataset.art===tippart&&a.dataset.text.includes(q.value.toLowerCase())&&(!l.value||a.dataset.liga===l.value));
    if(passt){zahlen['']++;zahlen[a.dataset.tag]=(zahlen[a.dataset.tag]||0)+1;}
    a.hidden=!passt||!!aktiverTag&&a.dataset.tag!==aktiverTag;
  });
  tagKnoepfe.forEach(b=>{
    b.querySelector('span').textContent=zahlen[b.dataset.tag]||0;
    b.hidden=!!b.dataset.tag&&!zahlen[b.dataset.tag]&&b.dataset.tag!==aktiverTag;
  });
  document.querySelectorAll('#t-aktuell section').forEach(s=>{const n=zahlen[s.dataset.tag]||0;s.hidden=!n||!!aktiverTag&&s.dataset.tag!==aktiverTag;s.querySelector('.day-badge').textContent=n+(n===1?' Spiel':' Spiele');});
  document.getElementById('leer').hidden=!!document.querySelector('#t-aktuell article:not([hidden])');
}
const artKnoepfe=document.querySelectorAll('button[data-art]');
function waehleArt(art){
  tippart=art;
  aktiverTag='';
  tagKnoepfe.forEach(b=>b.setAttribute('aria-pressed',!b.dataset.tag));
  artKnoepfe.forEach(b=>b.setAttribute('aria-pressed',b.dataset.art===art));
  document.querySelectorAll('[data-bilanz]').forEach(el=>el.hidden=el.dataset.bilanz!==art);
  filtern();
}
artKnoepfe.forEach(b=>b.onclick=()=>waehleArt(b.dataset.art));
waehleArt('ueber');
q.addEventListener('input',filtern);l.addEventListener('change',filtern);
tagKnoepfe.forEach(b=>b.addEventListener('click',()=>{
  aktiverTag=b.dataset.tag;
  tagKnoepfe.forEach(x=>x.setAttribute('aria-pressed',x===b));
  filtern();
}));
const tabs=document.querySelectorAll('.tab'),knoepfe=document.querySelectorAll('nav button');
let aktiv=-1;
function zeige(id){
  const ziel=[...knoepfe].findIndex(b=>b.dataset.tab===id);
  if(ziel===aktiv||ziel<0)return;
  tabs.forEach(t=>{
    const sichtbar=t.id==='t-'+id;
    t.classList.toggle('wechsel',sichtbar&&aktiv>=0);
    if(sichtbar)t.style.setProperty('--richtung',ziel>aktiv?'1':'-1');
    t.hidden=!sichtbar;
  });
  aktiv=ziel;
  document.querySelector('nav').style.setProperty('--i',ziel);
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
const reduziert=matchMedia('(prefers-reduced-motion: reduce)');
let bewegt=!reduziert.matches;
const bewegung=document.getElementById('bewegung');
function modus(){
 document.querySelector('main').classList.toggle('ruhig',!bewegt);
 bewegung.setAttribute('aria-pressed',String(bewegt));
 bewegung.textContent=bewegt?'Animation an':'Animation aus';
}
bewegung.onclick=()=>{bewegt=!bewegt;modus()};
modus();

document.querySelectorAll('.verlauf').forEach(block=>{
 const chart=block.querySelector('.chart'), karte=block.querySelector('.spielkarte');
 const spalten=[...chart.querySelectorAll('.saeule[data-treffer]')];
 const einheiten=block.querySelectorAll('.einheiten button');
 let offen=null,warten,vorwahl=null,fix=null,auswahl=null;
 const maximum=Math.max(...spalten.map(c=>c.querySelectorAll('.stapel button').length));
 const skala=4*Math.ceil(maximum/4);
 function skaliere(prozent){
   schliessen();
   einheiten.forEach((b,i)=>b.setAttribute('aria-pressed',String(Boolean(i)===prozent)));
   chart.querySelectorAll('.raster span').forEach((el,i)=>{
     el.textContent=prozent?(100-i*25)+'%':skala*(4-i)/4;
   });
   spalten.forEach(col=>{
     cancelAnimationFrame(col.frame);
     const k=Number(col.dataset.treffer);
     const h=100*k/(prozent?col.teile.length:skala);
     col.dataset.wert=h;
     col.querySelector('.stab b').textContent=prozent?Math.round(h)+'%':k;
     col.stand=0;
     bild(col,0);
   });
 }
 einheiten.forEach((b,i)=>b.onclick=()=>skaliere(Boolean(i)));
 spalten.forEach(col=>{
 const b=col.querySelector('.stab');
 col.teile=[...col.querySelectorAll('.stapel button')];
 col.teile.forEach(spiel);
 col.style.setProperty('--zoom',col.teile.length<12?1.09:1.35);
 col.stand=0;
 b.onpointerenter=e=>{
   if(e.pointerType!=='mouse'||fix)return;
   clearTimeout(warten);
   warten=setTimeout(()=>{if(b.isConnected&&!fix&&b.matches(':hover'))oeffnen(col)},140);
 };
 b.onpointerleave=()=>clearTimeout(warten);
 b.onclick=e=>{
   oeffnen(col);
   if(e.detail===0)col.teile[0].focus();
 };
 col.onpointerleave=e=>{
   if(e.pointerType==='mouse'&&!fix&&offen===col)schliessen();
 };
 col.onfocusout=e=>{
   if(!fix&&offen===col&&e.relatedTarget&&!col.contains(e.relatedTarget))schliessen();
 };
 });

 skaliere(true);
function weich(x){
 const t=Math.max(0,Math.min(x,1));
 return t*t*(3-2*t);
}
function bild(col,t){
 // Zuerst eine geschlossene Säule ausfahren, dann die Fugen von der Mitte aus öffnen.
 const h=Number(col.dataset.wert);
 const hub=weich(t/.43),teilen=weich((t-.43)/.28);
 const hoehe=h+(100-h)*hub;
 const stil=col.style,schmal=col.clientWidth<52;
 stil.setProperty('--hoehe',hoehe+'%');
 stil.setProperty('--anteil',(hoehe ? 100*h/hoehe : 0)+'%');
 stil.setProperty('--breite',((schmal?67:60)+(schmal?19:17)*hub)+'%');
 stil.setProperty('--mischung',100*hub+'%');
 stil.setProperty('--radius-oben',(schmal?9:14)*(h===100?1:1-weich(hub*3))+'px');
 stil.setProperty('--glas',1-teilen);
 col.teile.forEach((b,j)=>{
   const abstand=Math.abs(2*j-col.teile.length+1)/Math.max(1,col.teile.length-1);
   const spalt=weich((t-.43-.19*abstand)/.38);
   b.style.setProperty('--sicht',teilen*(1-.15*spalt));
   b.style.setProperty('--spalt',1.65*spalt+'px');
   b.style.setProperty('--rund',10*spalt+'px');
 });
}
function bewege(col,ziel){
 cancelAnimationFrame(col.frame);
 const start=performance.now(),von=col.stand;
 function schritt(jetzt){
   if(!col.isConnected)return;
   const delta=!bewegt?1:Math.max(0,jetzt-start)/(ziel?780:600);
   col.stand=ziel?Math.min(1,von+delta):Math.max(0,von-delta);
   bild(col,col.stand);
   if(ziel&&col.stand>=.88&&vorwahl&&!fix&&col.contains(vorwahl))vorwahl.vorschau();
   if(col.stand!==ziel)col.frame=requestAnimationFrame(schritt);
 }
 schritt(start);
}
function schliessen(){
 clearTimeout(warten);
 vorwahl=null;zu();
 if(!offen)return;
 const col=offen;
 offen=null;
 chart.classList.remove('fokus');
 col.classList.remove('aktiv');
 col.querySelector('.stapel').inert=true;
 col.querySelector('.stab').setAttribute('aria-expanded','false');
 bewege(col,0);
}
function oeffnen(col){
 if(offen===col)return;
 schliessen();offen=col;
 chart.classList.add('fokus');
 col.classList.add('aktiv');
 col.querySelector('.stab').setAttribute('aria-expanded','true');
 col.querySelector('.stapel').inert=false;
 bewege(col,1);
}
function zu(){
 if(fix)fix.setAttribute('aria-expanded','false');
 auswahl?.classList.remove("auswahl");fix=auswahl=null;karte.hidden=true;
}
function position(){
 if(!auswahl)return;
 const r=block.querySelector('.bereich').getBoundingClientRect(),b=auswahl.getBoundingClientRect(),w=karte.offsetWidth,h=karte.offsetHeight;
 let x=b.right-r.left+22,y=b.top-r.top+(b.height-h)/2;
 if(x+w>r.width)x=b.left-r.left-w-22;
 if(x<0){x=(r.width-w)/2;y=b.top-r.top>h+13?b.top-r.top-h-13:b.bottom-r.top+13}
 karte.style.left=x+'px';karte.style.top=y+'px'
}

function spiel(btn){
 const d=btn.dataset;
 function zeige(voll){
   if(fix&&!voll)return;
   if(!voll && offen?.stand<.88){vorwahl=btn;return}
   vorwahl=null;
   if(voll){zu();fix=btn;btn.setAttribute('aria-expanded','true')}
   auswahl?.classList.remove('auswahl');btn.classList.add('auswahl');auswahl=btn;
   karte.classList.toggle('offen',voll);
   karte.replaceChildren();
   if(voll){
     const kopf=document.createElement('div');
     kopf.className='kopf';
     kopf.textContent=d.liga+' · '+d.tag;
     const ende=document.createElement('button');
     ende.textContent='×';ende.setAttribute('aria-label','Schließen');ende.onclick=schliessen;
     kopf.append(ende);karte.append(kopf);
     for(const [name,tore] of [[d.heim,d.a],[d.gast,d.b]]){
       const paar=document.createElement('div'),zahl=document.createElement('b');
       paar.className='paar';zahl.textContent=tore;paar.append(name,zahl);karte.append(paar);
     }
     const fuss=document.createElement('div');
     fuss.className='fuss';
     fuss.textContent='Über '+block.dataset.markt+' Tore · '+(btn.classList.contains('ja')?'✓ Treffer':'× Kein Treffer');
     karte.append(fuss);
   }else{
     const stand=document.createElement('b');
     stand.textContent=d.a+':'+d.b;
     karte.append(d.kurzheim+'　',stand,'　'+d.kurzgast);
   }
   const neu=karte.hidden;karte.hidden=false;
   karte.style.transition=neu||voll?'none':'top .15s ease-out';position();
 }
 btn.vorschau=()=>zeige(false);
 btn.onpointerenter=e=>{if(e.pointerType==='mouse')zeige(false)};
 btn.onfocus=()=>{if(btn.matches(':focus-visible'))zeige(false)};
 btn.onpointerleave=btn.onblur=e=>{if(vorwahl===btn)vorwahl=null;if(!fix&&auswahl===btn&&!e.relatedTarget?.closest?.('.stapel button'))zu()};
 btn.onclick=()=>fix===btn?zu():zeige(true);

}
document.addEventListener('pointerdown',e=>{if(!karte.contains(e.target)&&!offen?.contains(e.target))schliessen()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&offen){const b=offen.querySelector('.stab');schliessen();b.focus()}});
window.addEventListener('resize',position);
});
"""


def kuerzel(name):
    """Kompakte Anzeige für alte Einträge, bei denen kein Teamcode vorliegt."""
    bekannt = {"Manchester United FC": "MUN", "Real Madrid CF": "RMA", "Club Atlético de Madrid": "ATM",
               "Bayer 04 Leverkusen": "B04", "Sport Lisboa e Benfica": "BEN", "AFC Ajax": "AJX",
               "Olympique de Marseille": "OM", "Olympique Lyonnais": "OL", "Crystal Palace FC": "CRY",
               "Stade Rennais FC 1901": "REN", "Borussia Dortmund": "BVB", "FC Porto": "POR"}
    if name in bekannt:
        return bekannt[name]
    teile = [t for t in name.split() if t.upper() not in {"FC", "AFC", "AS", "SV", "SC", "CF", "AC", "CA", "BC"}]
    return (teile or [name])[0][:3].upper()


def wochenverlauf(spiele, grenze, heute):
    """Abgeschlossene Spiele in acht Kalenderwochen nach Berliner Anstoßzeit."""
    start = heute - timedelta(days=heute.weekday() + 49)
    wochen = [[] for _ in range(8)]
    for s in sorted(spiele, key=lambda x: x["anstoss"]):
        tag = datetime.fromisoformat(s["anstoss"]).astimezone(BERLIN).date()
        if start <= tag <= heute and s.get("ergebnis") is not None:
            wochen[(tag - start).days // 7].append(s)
    n = sum(map(len, wochen))
    if not n:
        return '<p class="leise">In den letzten acht Wochen liegen noch keine Endstände für diese Auswahl vor.</p>'
    maximum = max(map(len, wochen))
    k = 0
    spalten = []
    for i, woche in enumerate(wochen):
        kw = (start + timedelta(weeks=i)).strftime("%V")
        titel = f'<span class="kw"><span>KW </span>{kw}</span>'
        if not woche:
            spalten.append(f'<div class="saeule leer" aria-label="KW {kw} ohne Ergebnisse">{titel}</div>')
            continue
        treffer, daneben = [], []
        for s in woche:
            a, b = s["ergebnis"]
            ok = a + b >= grenze
            heim, gast = html.escape(s["heim"]), html.escape(s["gast"])
            tag = datetime.fromisoformat(s["anstoss"]).astimezone(BERLIN).strftime("%d.%m.")
            text = f'{heim} {a}:{b} {gast} · {"Treffer" if ok else "Kein Treffer"}'
            (treffer if ok else daneben).append(
                f'<button class="{"ja" if ok else "nein"}" aria-label="{text}" aria-expanded="false" '
                f'data-heim="{heim}" data-gast="{gast}" data-a="{a}" data-b="{b}" '
                f'data-kurzheim="{html.escape(kuerzel(s["heim"]))}" data-kurzgast="{html.escape(kuerzel(s["gast"]))}" '
                f'data-liga="{html.escape(s["liga"])}" data-tag="{tag}"></button>')
        anzahl, richtig = len(woche), len(treffer)
        k += richtig
        wert = 100 * richtig / anzahl
        spalten.append(
            f'<div class="saeule" style="--hoehe:{wert:.4f}%;--anzahl:{anzahl}" data-treffer="{richtig}">'
            f'<button class="stab" aria-expanded="false" aria-label="KW {kw}, {richtig} von {anzahl} Spielen">'
            f'<b>{wert:.0f}%</b></button>{titel}<div class="stapel" inert>{"".join(daneben + treffer)}</div></div>')
    quote = f"{100*k/n:.1f}".replace(".", ",")
    raster = "".join(f'<div class="raster" style="top:{100-w}%"><span>{w}%</span></div>' for w in range(100,-1,-25))
    return (f'<div class="summary"><div><h2>Trefferquote</h2><div class="big">{quote}<span> %</span></div></div>'
            f'<div class="numbers">{k} Treffer<small>bei {n} {"Spiel" if n == 1 else "Spielen"}</small></div></div>'
            f'<div class="verlauf" data-markt="{grenze-1},5"><div class="line"><h2>Wochenverlauf</h2>'
            '<div class="einheiten" role="group" aria-label="Anzeige der Säulen">'
            '<button aria-pressed="false">Anzahl</button><button aria-pressed="true">Prozent</button></div></div>'
            f'<div class="bereich"><div class="chart" style="--minimum:{maximum*16}px">{raster}{"".join(spalten)}</div>'
            '<div class="spielkarte" hidden></div></div>'
            '<div class="hilfe"><span><i>■</i> Treffer　■ Kein Treffer</span><span>Säule berühren oder anklicken</span></div>'
            '<p class="legend">Eine Kachel pro Spiel. Striche markieren Wochen ohne Endstände.</p></div>')


def seite(treffer, geprueft, hinweis, h, weitere=(), analyse=None):
    if analyse is None:
        analyse = aussenseiter.ansicht(h, TAGE_VORAUS)
    e = html.escape
    z = lambda x: f"{x:.2f}".replace(".", ",")
    pr = lambda x: f"{x * 100:.0f} %"
    wochentage = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    wochenkurz = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    tagname = lambda dt: f"{wochentage[dt.weekday()]}, {dt:%d.%m.}"

    # --- Reiter 1: Aktuell
    tage, ligen, anzahl = {}, set(), 0
    for s in sorted(treffer, key=lambda s: s["anstoss"]):
        if MIN_QUOTE and (s["quote"] is None or s["quote"] < MIN_QUOTE):
            continue
        zeit = s["anstoss"].astimezone(BERLIN)
        tag_id = zeit.date().isoformat()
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
            neu = s.get("p25_neu")
            if neu is None:
                neu = kalibriert25(s["p25"])
            extra = (f'<div class="k25"><b>Über 2,5 möglich</b> · Quote <b>{q25}</b><br>'
                     f'<span class="leise">Ø-Summe {z(s["summe"])} · H2H Ø {z(s["h2h"]["schnitt"])} · '
                     f'Poisson {pr(s["p25"])}</span><br><b>Kalibrierte Schätzung {pr(neu)}</b></div>')
        eintrag = h["spiele"].get(str(s["id"]), {})
        for feld, linie in (("quote", "1,5"), ("quote25", "2,5")):
            if feld == "quote25" and not s["kandidat25"]:
                continue
            tipp = eintrag.get("erste_tipps", {}).get(feld, {})
            test = tipp.get("gegentortest") if tipp.get("anstoss") == s["anstoss"].isoformat() else None
            if test:
                if test["passt"]:
                    kennzeichen += f' <small class="hit">Gegentorfilter ✓ Über {linie}</small>'
                status = "erfüllt" if test["passt"] else "nicht erfüllt"
                extra += (f'<p><b>Gegentorfilter Über {linie} · {status}</b><br>Ø Gegentore beim Ersttipp '
                          f'· Heim {z(test["heim"])} · Gast {z(test["gast"])}</p>')
        tage.setdefault(tag_id, (tagname(zeit), f"{wochenkurz[zeit.weekday()]} {zeit:%d.%m.}", []))[2].append(
            f'<article data-art="ueber" data-liga="{e(s["liga"])}" data-tag="{tag_id}" data-text="{e((s["heim"] + " " + s["gast"]).lower())}">'
            f'<details><summary><span class="teams"><small>{zeit:%H:%M} Uhr · {e(s["liga"])}</small>'
            f'{e(s["heim"])} – {e(s["gast"])}{kennzeichen}</span>'
            f'<b class="quote"><small>Über 1,5</small>{quote}</b></summary>'
            f'<div class="werte"><div><span>Ø {e(s["heim"])}</span>{z(s["a"]["schnitt"])}</div>'
            f'<div><span>Ø {e(s["gast"])}</span>{z(s["b"]["schnitt"])}</div>'
            f'<div><span>Ø H2H ({s["h2h"]["anzahl"]})</span>{z(s["h2h"]["schnitt"])}</div></div>{extra}'
            f'{quotenanalyse.karte(s)}{teams}<p><b>Direkte Duelle</b></p><ul>{duelle}</ul>'
            f'</details></article>')
        ligen.add(s["liga"])
        anzahl += 1
    for s in sorted(weitere, key=lambda x: x["anstoss"]):
        zeit = s["anstoss"].astimezone(BERLIN)
        tag_id = zeit.date().isoformat()
        ligen.add(s["liga"])
        karten = tage.setdefault(tag_id, (tagname(zeit), f"{wochenkurz[zeit.weekday()]} {zeit:%d.%m.}", []))[2]
        for art, kurz, info in filteransicht.karten(s):
            karten.append(
                f'<article hidden data-art="{art}" data-tag="{tag_id}" data-liga="{e(s["liga"])}" '
                f'data-text="{e((s["heim"] + " " + s["gast"]).lower())}"><details><summary>'
                f'<span class="teams"><small>{zeit:%H:%M} Uhr · {e(s["liga"])}</small>'
                f'{e(s["heim"])} – {e(s["gast"])}<small class="hit">{kurz}</small></span>'
                f'<b class="quote" aria-hidden="true"></b></summary>{info}</details></article>')
    tage = dict(sorted(tage.items()))
    tag_pills = ""
    if tage:
        kn = "".join(f'<button data-tag="{tid}" aria-pressed="false">{tkurz}<span>{len(k)}</span></button>'
                     for tid, (_, tkurz, k) in tage.items())
        tag_pills = (f'<div class="day-pills" role="group" id="day-pills" aria-label="Tag filtern">'
                     f'<button data-tag="" aria-pressed="true">Alle<span>{anzahl}</span></button>{kn}</div>')
    aktuell = "".join(
        f'<section data-tag="{tid}"><div class="day-head"><div class="day-title">{tlang}</div>'
        f'<span class="day-badge">{len(k)} {"Spiel" if len(k) == 1 else "Spiele"}</span></div>'
        f'<div class="spiele">{"".join(k)}</div></section>'
        for tid, (tlang, _, k) in tage.items()
    )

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
            f'<nav class="switch" aria-label="Ansicht"><button data-tab="aktuell">Aktuell</button><button data-tab="kombis">Kombis</button>'
            f'<button data-tab="ergebnisse">Ergebnisse</button><button data-tab="auswertung">Auswertung</button></nav></header>'
            f'<div class="tab" id="t-aktuell">{filteransicht.auswahl()}<div class="filter"><input id="suche" type="search" '
            f'aria-label="Mannschaft suchen" placeholder="Mannschaft suchen"><select id="liga" aria-label="Liga">'
            f'<option value="">Alle Ligen</option>{optionen}</select></div>'
            f'<p class="leise" data-bilanz="ueber">{anzahl} Treffer aus {geprueft} Spielen {e(hinweis)}</p>'
            f'<p hidden class="leise" data-bilanz="team">Mindestens zwei eigene Tore · Form der letzten '
            f'{SPIELE} Spiele ohne direkte Duelle · Statistik ohne Buchmacherquoten</p>'
            f'<p hidden class="leise" data-bilanz="unter">Gesamttore beider Teams · Letzte {SPIELE} Spiele '
            f'und direkte Duelle · Statistik ohne Buchmacherquoten</p>'
            f'{tag_pills}<p hidden id="leer">Keine Spiele für diese Suche.</p>{aktuell}</div>'
            f'{kombis.ansicht(h, BERLIN)}<div class="tab" hidden id="t-ergebnisse">{filteransicht.auswahl()}'
            f'<div data-bilanz="ueber">{fussballtest.gegentorbilanz(h, BERLIN, p_ueber, MIN_GEGENTORE_TEST_15, markt=0)}'
            f'{fussballtest.gegentorbilanz(h, BERLIN, p_ueber, MIN_GEGENTORE_TEST)}'
            f'{ergebnisse_html}</div>{filteransicht.bilanz(h, BERLIN)}</div>'
            f'<div class="tab" hidden id="t-auswertung">{auswertung}{quotenanalyse.ansicht(h, BERLIN, form, h2h, auswahl, beendet, tore, p_ueber)}{wettkonto.ansicht(h)}<h2 class="analysen">Weitere Analysen</h2>{torverlauf.ansicht(TAGE_VORAUS)}{analyse}{paralleltest.ansicht(h)}{optimierung.bericht(form, h2h, wilson)}{ruecktest()}</div>'
            f'<footer>Stand {stand}<button id="bewegung" aria-label="Animation"></button><button id="glas" aria-pressed="true">Glaseffekt an</button></footer>'
            f'</main><script>{SKRIPT}</script></body></html>')


def main():
    FD_AUFRUFE.clear()
    h = laden()
    try:
        ergebnisse(h)
    except Exception as err:  # alte Ergebnisse duerfen den Lauf nicht verhindern
        print("Ergebnisse nicht abrufbar:", type(err).__name__, getattr(err, "code", ""))
    speichern(h)
    try:
        treffer, geprueft, cache, namen, weitere = suche(h.setdefault("paralleltest", {}))
    finally:
        print(f"football-data | Versuche: {FD_AUFRUFE['gesamt']} | Wiederholungen: {FD_AUFRUFE['wiederholt']}")
    try:
        hinweis = quoten(treffer, h, vorsprung.vormerken(h, TAGE_VORAUS, datetime.now(BERLIN)))
    except Exception as err:  # Liste auch ohne Quoten anzeigen
        print("Quotenfehler:", type(err).__name__, getattr(err, "code", ""))
        hinweis = "· Quoten derzeit nicht abrufbar"
    merken(h, treffer)
    filterlogik.speichern(h, weitere)
    kombis.bilden(h, treffer)
    teams, ligen = statistik(cache, namen)
    h["teams"].update(teams)
    for name, v in ligen.items():
        if v["n"] >= h["ligen"].get(name, {"n": 0})["n"]:
            h["ligen"][name] = v
    analyse = aussenseiter.ansicht(h, TAGE_VORAUS, speichern=True)
    speichern(h)
    os.makedirs("public", exist_ok=True)
    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(seite(treffer, geprueft, hinweis, h, weitere, analyse))


if __name__ == "__main__":
    if "--pruefen" in sys.argv:
        offen = next(offene_spiele(laden(), datetime.now(timezone.utc), kurz=True), None)
        print("fussball=" + ("ja" if offen else "nein"))
    elif "--endstaende" in sys.argv:
        h = laden()
        anzahl = ergebnisse(h, kurz=True)
        if anzahl:
            speichern(h)
        print("Neue Fußball-Endstände", anzahl)
    else:
        main()
