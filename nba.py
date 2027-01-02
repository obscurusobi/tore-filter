"""NBA-Tagesübersicht und Auswertung, unabhängig vom Fußballabruf."""

import nba_de
import pulse_nba
import nba_value
import nba_tabelle
import rollen_kalibrierung
import kursverlauf
import matchup
import wurfzonen
import nba_duell
import nba_minuten
import nba_kalibrierung
import gesamt
import csv
import json
from math import isfinite
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

DATEI = Path("data/nba.json")
# GitHub startet geplante Prüfungen teils mit mehr als einer Stunde Abstand.
VORLAUF = timedelta(minutes=80)
BERLIN = ZoneInfo("Europe/Berlin")
OST = ZoneInfo("America/New_York")
ANBIETER = ",".join(nba_de.DE)
TEAMS = dict(
    zip(
        "Hawks Celtics Nets Hornets Bulls Cavaliers Mavericks Nuggets Pistons Warriors Rockets Pacers Clippers Lakers Grizzlies Heat Bucks Timberwolves Pelicans Knicks Thunder Magic 76ers Suns Blazers Kings Spurs Raptors Jazz Wizards".split(),
        "ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS".split(),
    )
)


def abruf(url):
    with urlopen(url, timeout=40) as r:
        return r.read().decode("utf-8-sig")


def norm(name):
    name = (
        unicodedata.normalize("NFKD", name.lower().replace("đ", "d"))
        .encode("ascii", "ignore")
        .decode()
    )
    return re.sub("[^a-z0-9]", "", re.sub(r" (jr\.?|sr\.?|ii|iii|iv)$", "", name))


def statistik(jetzt):
    jahr = jetzt.year + (jetzt.month >= 10)
    url = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/nba_stats_player_game_logs/"
    daten = {}
    for r in csv.DictReader(abruf(url + f"player_game_logs_{jahr}.csv").splitlines()):
        wer = r["player_name"]
        daten[r["player_id"], r["game_date"]] = [
            wer,
            r["team_abbreviation"],
            r["matchup"].split()[-1],
            *[int(r[k]) for k in ("pts", "reb", "ast", "stl", "blk")],
            float(r["min"] or 0),
            *[int(r[k] or 0) for k in ("fga","fg3a","fta","oreb","tov")], "", int(r["fg3m"]), int(r["ftm"]), "@" not in r["matchup"],

        ]
    if not daten:
        raise ValueError("Keine Spielerdaten")
    zusatz = 0
    try:
        basis = "https://raw.githubusercontent.com/xtheredshirtx/fanduel-player-data/main/NBA/"
        text = abruf(basis + "README.md")
        datei = max(re.findall(rf"NBA_players_game_log_{jahr-1}-{jahr%100:02}_as_of_[0-9-]+[.]csv", text))
        link = basis + "csv/" + datei
        for r in csv.DictReader(abruf(link).splitlines()):
            key = r["ID"], r["Date"]
            if key in daten:
                daten[key][14] = r["Pos"]
            if key not in daten and float(r["Minutes"]) > 0:
                daten[key] = [
                    r["Player"],
                    r["Team"],
                    r["Opp"].strip("@ "),
                    *[
                        int(r[k])
                        for k in ("Points", "Rebounds", "Assists", "Steals", "Blocks")
                    ],
                    float(r["Minutes"]),
                    *[int(r[k] or 0) for k in ("FGA","3PA","FTA","Off Reb","Turnovers")],r["Pos"], int(r["3PM"]), int(r["FTM"]), "@" not in r["Opp"],
                ]
                zusatz += 1
    except Exception as e:
        print("Ergänzung fehlt", type(e).__name__)
        zusatz = None
    return daten, zusatz


def gruppen(daten):
    spieler = {}
    for (pid, tag), (name, team, gegner, *werte) in sorted(
        daten.items(), key=lambda x: x[0][1], reverse=True
    ):
        p = spieler.setdefault(pid, dict(name=name, team=team, tage=[]))
        p["tage"].append([tag, team, gegner, *werte])
    return spieler


def doppelt(werte):
    return sum(x >= 10 for x in werte[:5]) >= 2


def rollenvergleich(spieler):
    """Saisonvergleich für die zwei besten Punktesammler pro Team."""
    from collections import Counter, defaultdict
    kader = defaultdict(dict)
    anzahl = Counter()
    for pid, p in spieler.items():
        team = p["team"]
        reihe = []
        for r in p["tage"]:
            if r[1] != team:
                break  # Keine Einsätze vor einem Teamwechsel verwenden.
            if len(r) >= 9 and r[8] > 0:
                reihe.append(r)
                anzahl[tuple(r[:3])] += 1
        if reihe:
            kader[team][pid] = reihe
    vergleiche = {}
    for team, roster in kader.items():
        scorer = sorted((i for i in roster if len(roster[i]) >= 10),
                         key=lambda i: sum(r[3] for r in roster[i])/len(roster[i]),
                         reverse=True)[:2]
        for pid, reihe in roster.items():
            for star in scorer:
                if star == pid:
                    continue
                tage = {tuple(r[:3]) for r in roster[star]}
                gruppen = {"mit": [], "ohne": []}
                for r in reihe:
                    key = tuple(r[:3])
                    if r[0] < roster[star][-1][0] or anzahl[key] < 8:
                        continue
                    gruppe = "mit" if key in tage else "ohne"
                    gruppen[gruppe].append([r[8], r[3], int(doppelt(r[3:8])), r[0]])
                vergleiche.setdefault(pid, {})[star] = gruppen
    return vergleiche


def rollensignal(t, vergleiche, status):
    # Keine Anpassung der Quote oder der historischen Trefferanteile.
    aus = [g for pid, g in vergleiche.items() if status.get(pid, [""])[0] == "aus"]
    if len(aus) != 1:
        return 0
    mit, ohne = aus[0]["mit"], aus[0]["ohne"]
    if min(len(mit), len(ohne)) < 5:
        return 0

    def bilanz(rows):
        def trifft(r):
            if t["markt"] == "DD":
                return r[2]
            return r[1] > t["linie"] if t["markt"] == "Über" else r[1] < t["linie"]
        return (sum(r[0] for r in rows)/len(rows), sum(r[1] for r in rows)/len(rows),
                sum(trifft(r) for r in rows)/len(rows))

    minuten, punkte, anteil = [a-b for a,b in zip(bilanz(ohne), bilanz(mit))]
    richtung = -1 if t["markt"] == "Unter" else 1
    for signal in (1, -1):
        if (minuten*richtung*signal >= 2 and anteil*signal >= 0.1-1e-9
                and (t["markt"] == "DD" or punkte*richtung*signal >= 2)):
            return signal
    return 0


def auswerten(tipps, spieler, jetzt):
    for t in tipps:
        if "wert" in t:
            continue
        start = datetime.fromisoformat(t["zeit"])
        if jetzt < start + timedelta(hours=4):
            continue
        for tag, team, gegner, *werte in spieler.get(t["id"], {}).get("tage", []):
            if (
                tag == str(start.astimezone(OST).date())
                and sorted([team, gegner]) == t["teams"]
            ):
                t["wert"] = int(doppelt(werte)) if t["markt"] == "DD" else werte[0]
                break


def ergebnisfaellig(t, jetzt):
    seit = jetzt - datetime.fromisoformat(t["zeit"])
    return timedelta(minutes=105) <= seit < timedelta(hours=8)


def value_eintraege(h, vergleich=True):
    return [t for k in ("multiA","multiB","multiC","multiD","multiTraining","altA","altB","altC","alternativenArchiv", "valueArchiv", "valueA", "valueB", "valueC", "fehlerArchiv", "heatA", "heatB", "heatC","heatD","heatE","heatF","heatG","heatH","heatI","heatJ","heatK","heatL","heatM","heatN",*("heat"+str(i) for i in range(10) if vergleich))
            for t in h.get(k, {}).values()]


def ergebnisse_offen(h, jetzt):
    return any("wert" not in t and ergebnisfaellig(t, jetzt) for t in h.get("tipps", [])+h.get("altDE", [])+value_eintraege(h)) or any(
        "punkte" not in t and ergebnisfaellig(t, jetzt) for t in h.get("strategien", {}).values()
    )


ESPN_NBA = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/"


def endwerte(event, teams):
    spiel = json.loads(abruf(ESPN_NBA + "summary?event=" + str(event)))
    if spiel["header"]["competitions"][0]["status"]["type"]["name"] != "STATUS_FINAL":
        return {}
    werte = {}
    for seite in spiel["boxscore"]["players"]:
        team = TEAMS.get(seite["team"]["displayName"].split()[-1])
        if team not in teams:
            return {}
        gruppe = seite["statistics"][0]
        for person in gruppe["athletes"]:
            if person.get("didNotPlay") or not person.get("stats"):
                continue
            statistik = dict(zip(gruppe["labels"], person["stats"]))
            try:
                if not any(float(x) > 0 for x in str(statistik["MIN"]).split(":")):
                    continue
                zahlen = [int(statistik[k]) for k in ("PTS", "REB", "AST", "STL", "BLK")]
            except (KeyError, ValueError, TypeError):
                continue
            key = team, norm(person["athlete"]["displayName"])
            werte[key] = zahlen if key not in werte else None
    return werte


def spielerergebnisse(h, jetzt):
    # Pro Spieltag eine Übersicht und nur für beendete Partien ein Spielbericht.
    offen = {}
    for t in h.get("tipps", [])+h.get("altDE", [])+value_eintraege(h):
        if "wert" not in t and ergebnisfaellig(t, jetzt):
            tag = datetime.fromisoformat(t["zeit"]).astimezone(OST).strftime("%Y%m%d")
            offen.setdefault(tag, []).append(t)
    for tag, tipps in offen.items():
        try:
            spiele = json.loads(abruf(ESPN_NBA + "scoreboard?dates=" + tag))["events"]
        except Exception as exc:
            print("NBA-Spielstände fehlen", tag, type(exc).__name__)
            continue
        for e in spiele:
            try:
                if e["status"]["type"]["name"] != "STATUS_FINAL":
                    continue
                teams = {TEAMS.get(x["team"]["displayName"].split()[-1])
                         for x in e["competitions"][0]["competitors"]}
                zeit = datetime.fromisoformat(e["date"])
                gruppe = [t for t in tipps if "wert" not in t and set(t["teams"]) == teams
                          and abs(zeit - datetime.fromisoformat(t["zeit"])) < timedelta(hours=4)]
                if not gruppe:
                    continue
                box = endwerte(e["id"], teams)
                for t in gruppe:
                    zahlen = box.get((t["team"], norm(t["name"])))
                    if zahlen:
                        t["wert"] = int(doppelt(zahlen)) if t["markt"] == "DD" else zahlen[0]
            except Exception as exc:
                print("NBA-Spielbericht fehlt", tag, type(exc).__name__)


def marktpreise(event, spieler, ganze=False):
    teams = sorted(TEAMS[event[k].split()[-1]] for k in ("home_team", "away_team"))
    lookup = {}
    for pid, p in spieler.items():
        if p["team"] in teams:
            lookup.setdefault(norm(p["name"]), []).append(pid)
    preise, nein = {}, {}
    for b in nba_de.deutsch(event)["bookmakers"]:
        for m in b["markets"]:
            for o in m["outcomes"]:
                ids = lookup.get(norm(o.get("description", "")), [])
                preis = o.get("price")
                if len(ids) != 1 or not isinstance(preis, (int, float)) or not isfinite(preis) or preis <= 1:
                    continue
                if o["name"] == "No" and m.get("key") == "player_double_double":
                    nein.setdefault(ids[0], {})[b["title"]] = preis
                    continue
                if o["name"] not in ("Yes", "Over", "Under"):
                    continue
                markt = {"Yes": "DD", "Over": "Über", "Under": "Unter"}[o["name"]]
                linie = o.get("point") if markt != "DD" else None
                if markt != "DD" and (linie is None or (not ganze and float(linie).is_integer())):
                    continue
                preise.setdefault((ids[0], markt, linie), {})[b["title"]] = o["price"]
    return preise, nein, teams


def analysieren(event, spieler, jetzt):
    preise, nein, teams = marktpreise(event, spieler)
    for (pid, markt, linie), kurse in preise.items():
        p = spieler[pid]
        tage = p["tage"][:20]
        serie = [
            int(
                doppelt(r[3:])
                if markt == "DD"
                else r[3] > linie
                if markt == "Über"
                else r[3] < linie
            )
            for r in tage
        ]
        alt = (
            jetzt.astimezone(OST).date() - datetime.fromisoformat(tage[0][0]).date()
        ).days > 10
        abstand = round(100 * (sum(serie) / len(serie) - 1 / max(kurse.values())), 1)
        yield dict(
            id=pid,
            name=p["name"],
            team=p["team"],
            teams=teams,
            markt=markt,
            linie=linie,
            zeit=event["commence_time"],
            spiel=event["id"],
            kurse=kurse,
            **({"nein": nein[pid]} if markt == "DD" and pid in nein else {}),
            serie=serie,
            alt=alt,
            abstand=abstand,
            auffaellig=not alt
            and len(serie) == 20
            and sum(serie[:10]) >= 7
            and abstand >= 10,
            stand=jetzt.isoformat(),
        )


def api(h, pfad="", **params):
    url = "https://api.the-odds-api.com/v4/sports/basketball_nba/events" + pfad
    if pfad == "/odds":
        url = url.replace("/events/odds", "/odds")
    with urlopen(
        url + "?" + urlencode(dict(params, apiKey=os.environ["THE_ODDS_API_KEY"])),
        timeout=25,
    ) as r:
        h["rest"] = int(r.headers["x-requests-remaining"])
        print("Credits übrig", h["rest"])
        return json.load(r)


VERLETZUNGEN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"


def einsatzbericht(daten, spieler, jetzt):
    stand = datetime.fromisoformat(daten["timestamp"])
    if not -timedelta(minutes=10) <= jetzt - stand <= timedelta(hours=4):
        raise ValueError("Veralteter Bericht")
    meldungen = {}
    teams = set()
    for team in daten["injuries"]:
        kuerzel = TEAMS[team["displayName"].split()[-1]]
        teams.add(kuerzel)
        for eintrag in team["injuries"]:
            name = norm(eintrag["athlete"]["displayName"])
            status = eintrag["status"].lower()
            art = ((eintrag.get("details") or {}).get("fantasyStatus") or {}).get("abbreviation")
            if status == "out" and art not in ("GTD", "DTD"):
                code = "aus"
            elif status in ("day-to-day", "questionable", "doubtful", "probable") or art == "GTD":
                code = "fraglich"
            else:
                code = "unklar"
            meldungen.setdefault(name, []).append((kuerzel, code, eintrag["date"][:10]))
    if not teams or not meldungen:
        raise ValueError("Leerer Bericht")
    status = {}
    for pid, person in spieler.items():
        name = norm(person["name"])
        team = person["team"]
        treffer = [m for m in meldungen.get(name, []) if m[0] == team]
        if len(treffer) == 1:
            status[pid] = list(treffer[0][1:])
        elif name in meldungen or team not in teams:
            status[pid] = ["unklar", ""]
    return dict(stand=stand.isoformat(), status=status, teams=len(teams), abdeckung=sorted(teams))


EINSATZ_FENSTER = timedelta(minutes=40)


def einsatz_faellig(h, jetzt):
    """Ein gemeinsamer ESPN-Abruf für alle zeitnah beginnenden Spiele."""
    stand = h.get("einsatz", {}).get("geprueft")
    letzte = datetime.fromisoformat(stand) if stand else None
    for zeit in {t["zeit"] for t in h.get("tipps", [])}:
        start = datetime.fromisoformat(zeit)
        if jetzt < start <= jetzt + EINSATZ_FENSTER:
            if letzte is None or letzte < start - EINSATZ_FENSTER:
                return True
    return False


# Drei Vergleichsspiele ohne Topscorer erhalten zusammen 50 % Gewicht.
BASISGEWICHT = 3


def schaetzung(t, person, rollen, status):
    """Ausfallspiele und übrige Einsätze getrennt gewichten."""
    serie = t["serie"]
    tage = person["tage"][:20]
    if (len(serie) != 20 or len(tage) != 20 or t["alt"]
            or any(len(r) < 9 or r[8] <= 0 or r[1] != t["team"] for r in tage)):
        return None
    # Bei aktualisierter Historie keine neuen Minuten mit alten Treffern mischen.
    def trifft(r):
        if t["markt"] == "DD":
            return int(doppelt(r[3:8]))
        return int(r[3] > t["linie"] if t["markt"] == "Über" else r[3] < t["linie"])
    if [trifft(r) for r in tage] != serie:
        return None
    def anteil(gewichte):
        return 100 * sum(k*w for k,w in zip(serie,gewichte)) / sum(gewichte)
    aktuell = sum(r[8] for r in tage[:5])/5
    basis = sum(r[8] for r in tage)/20
    staerke = min(0.5, abs(aktuell-basis)/10)
    gewichte = [1 + staerke * max(0, 1-abs(r[8]-aktuell)/10) for r in tage]
    minutenwert = anteil(gewichte)
    aus = [pid for pid in rollen if status.get(pid, [""])[0] == "aus"]
    # Erste Gewichtung parallel auf exakt derselben Momentaufnahme.
    leicht = gewichte.copy()
    if len(aus) == 1:
        vergleich = rollen[aus[0]]
        fehltage = {r[3] for r in vergleich["ohne"] if len(r)>3}
        gemeinsam = {r[3] for r in vergleich.get("mit",[]) if len(r)>3}
        anzahl = sum(r[0] in fehltage for r in tage)
        if anzahl >= 3 and sum(r[0] in gemeinsam for r in tage) >= 3:
            for i, r in enumerate(tage):
                if r[0] in fehltage:
                    leicht[i] += min(0.5, anzahl/10)
    vorher = anteil(leicht)
    vergleichswert = dict(wert=round(vorher,1), auffaellig=sum(serie[:10]) >= 7 and
                          round(vorher-100/max(t["kurse"].values()),1) >= 10)
    wert = minutenwert
    info = {}
    n = 0
    if aus:
        # Bei mehreren Ausfällen nur Spiele mit derselben Kombination zählen.
        listen = [{r[3]: r for r in rollen[pid]["ohne"] if len(r) > 3} for pid in aus]
        tage_ohne = set.intersection(*(set(liste) for liste in listen))
        n = len(tage_ohne)
        if n:
            def passt(r):
                if t["markt"] == "DD":
                    return r[2]
                return r[1] > t["linie"] if t["markt"] == "Über" else r[1] < t["linie"]
            k = sum(passt(listen[0][tag]) for tag in tage_ohne)
            rest = [w if r[0] not in tage_ohne else 0 for r,w in zip(tage,gewichte)]
            # Die Ausfallspiele nicht nochmals im Rest einrechnen.
            gewicht = max(n/(n+BASISGEWICHT), 1-sum(rest)/sum(gewichte))
            restwert = anteil(rest) if sum(rest) else None
            wert = gewicht*100*k/n + (1-gewicht)*(restwert or 0)
            info = dict(stars=aus, gewicht=round(100*gewicht,1), treffer=k,
                        restwert=round(restwert,1) if restwert is not None else None)
    return dict(wert=round(wert,1), minutenwert=round(minutenwert,1),
                min5=round(aktuell,1), min20=round(basis,1), ohne=n,
                star=aus[0] if info else None, version=2, vorher=vergleichswert, **info,
                abstand=round(wert-100/max(t["kurse"].values()),1))


def gold_sichern(h, jetzt):
    """Je Partie ausschließlich den letzten Vergleich vor Spielbeginn festhalten."""
    bericht = h.get("einsatz", {})
    status = bericht.get("status", {})
    starts = {}
    for t in h["tipps"]:
        start = datetime.fromisoformat(t["zeit"])
        if start > jetzt:
            starts.setdefault(t["spiel"], set()).add(t["id"])
    for spiel, ids in starts.items():
        if not bericht.get("stand"):
            h.get("gold", {}).pop(spiel, None)
            h.get("goldForm", {}).pop(spiel, None)
            continue
        gold, form = {}, {}
        for pid in ids:
            p = h["spieler"].get(pid)
            if not p or pid in status or not p.get("tage"):
                continue
            if (datetime.fromisoformat(h["stand"]) - datetime.fromisoformat(p["tage"][0][0])).days > 10:
                continue
            for star, rolle in h.get("rollen", {}).get(pid, {}).items():
                if status.get(star, [""])[0] != "aus" or h["spieler"].get(star, {}).get("team") != p["team"]:
                    continue
                mit, ohne = rolle["mit"], rolle["ohne"]
                if min(len(mit), len(ohne)) < 3:
                    continue
                minuten, punkte = [sum(r[i] for r in ohne)/len(ohne) - sum(r[i] for r in mit)/len(mit)
                                    for i in (0, 1)]
                if minuten >= 2 and punkte >= 2:
                    gold.setdefault(pid, []).append(star)
                    form.setdefault(pid, []).append(dict(name=h["spieler"][star].get("name", star),
                        minuten=minuten, punkte=punkte, mit=len(mit), ohne=len(ohne)))
        h.setdefault("goldForm", {})[spiel] = form
        h.setdefault("gold", {})[spiel] = gold


def pruefe_einsaetze(h, jetzt):
    try:
        bericht = einsatzbericht(json.loads(abruf(VERLETZUNGEN)), h["spieler"], jetzt)
        bericht["geprueft"] = jetzt.isoformat()
        print("ESPN-Teams", bericht["teams"], "Spieler mit Hinweis", len(bericht["status"]))
    except Exception as e:
        print("::warning::Einsatzprüfung nicht verfügbar", type(e).__name__)
        bericht = {}
    h["einsatz"] = bericht
    gold_sichern(h, jetzt)
    for t in h["tipps"]:
        if datetime.fromisoformat(t["zeit"]) <= jetzt:
            continue
        t["rolle"] = rollensignal(t, h.get("rollen", {}).get(t["id"], {}),
                                  bericht.get("status", {}))
        t.setdefault("statistisch", t["auffaellig"])
        erlaubt = bool(bericht) and t["id"] not in bericht["status"]
        modell = schaetzung(t, h["spieler"][t["id"]], h.get("rollen", {}).get(t["id"], {}),
                            bericht["status"]) if erlaubt else None
        t["modell"] = modell
        t["prognoseStand"] = jetzt.isoformat()
        t["matchup"] = matchup.prognose(t,h["spieler"][t["id"]],h.get("rollen",{}).get(t["id"],{}),h.get("profile")) if modell else None
        t["auffaellig"] = erlaubt and (t["statistisch"] if not modell else
                                      sum(t["serie"][:10]) >= 7 and modell["abstand"] >= 10)


def spieltag(zeit):
    # Mittag UTC trennt den US-Abend von den Spielen des nächsten Tages.
    return (zeit.astimezone(timezone.utc) - timedelta(hours=12)).date()


def planen(h, spiele, tag):
    mittag = datetime.combine(tag, datetime.min.time(), timezone.utc) + timedelta(hours=12)
    starts = [datetime.fromisoformat(s["commence_time"]) for s in spiele]
    erste = min((z for z in starts if spieltag(z) == tag), default=None)
    if erste is None:
        # Der Quotenanbieter listet den nächsten Spieltag teils noch nicht.
        try:
            url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates="
            events = json.loads(abruf(url + tag.strftime("%Y%m%d")))["events"]
            zeiten = [datetime.fromisoformat(e["date"]) for e in events if e.get("date")]
            erste = min((z for z in zeiten if spieltag(z) == tag), default=None)
        except Exception as e:
            print("NBA-Ersatzspielplan fehlt", type(e).__name__)
    # Prüfungen zur Minute 15 mit Puffer vor dem ersten Spiel.
    termin = mittag + timedelta(hours=9, minutes=15)
    if erste:
        termin = (erste - timedelta(minutes=90)).replace(minute=15, second=0, microsecond=0)
        termin = max(mittag + timedelta(hours=1, minutes=15),
                     min(termin, mittag + timedelta(hours=14, minutes=15)))
    h["plan"] = {"tag":str(tag), "termin":termin.isoformat(),
                 "erstes":erste.isoformat() if erste else None}


def abruf_ab(plan):
    ziel = datetime.fromisoformat(plan["termin"])
    mittag = datetime.fromisoformat(plan["tag"]).replace(hour=12, tzinfo=timezone.utc)
    return max(mittag, ziel - VORLAUF)


def faellig(h, jetzt):
    plan = h.get("plan", {})
    tag = spieltag(jetzt)
    if plan.get("tag") == str(tag):
        return jetzt >= abruf_ab(plan)
    if plan.get("tag", "") > str(tag):
        return False
    return (jetzt.hour < 12 or jetzt.hour >= 21)


def monatsplan(h, jetzt, heute):
    """Noch ausstehende Partien nach dem aktuellen NBA-Spieltag, bis zum UTC-Monatswechsel."""
    tag = spieltag(jetzt) + timedelta(days=1)
    tage = []
    while tag.month == jetzt.month:
        tage.append(tag.isoformat())
        tag += timedelta(days=1)
    # Wenn selbst 15 Spiele täglich ins Budget passen, ist kein Netzabruf nötig.
    if h["rest"] >= 2 * heute + 1 + 31 * len(tage):
        return 15 * len(tage), len(tage)
    cache = h.get("spielzahlen", {})
    h["spielzahlen"] = cache = {k: v for k, v in cache.items() if k in tage}
    # Kostenlose Spielpläne nur einmal je Datum laden. Bei Störungen nicht
    # für jedes weitere Datum auf eine Zeitüberschreitung warten.
    for datum in tage:
        if datum in cache:
            continue
        try:
            url = ESPN_NBA + "scoreboard?dates=" + datum.replace("-", "")
            events = json.loads(abruf(url))["events"]
            cache[datum] = len({e["id"] for e in events})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print("Spielplan unvollständig, Reserve mit 15 Spielen je fehlendem Tag", type(exc).__name__)
            break
    return sum(cache.get(k, 15) for k in tage), len(tage)


def dd_budget(rest, heute, weitere, tage):
    """Eine Gesamtquoten-Abfrage je Tag. Fehlende Credits anteilig auf Spieltage verteilen."""
    spiele = heute + weitere
    frei = max(0, rest - (tage + 1) - spiele - kursverlauf.PUFFER - kursverlauf.PRO_TAG*(tage+1))
    return min(heute, frei * heute // spiele) if spiele else 0


def aktualisieren(h, jetzt):
    daten, zusatz = statistik(jetzt)
    spieler = gruppen(daten)
    tipps = h.setdefault("tipps", [])
    auswerten(tipps, spieler, jetzt)
    h.update(
        spieler={i: dict(p, tage=p["tage"][:20]) for i, p in spieler.items()},
        rollen=rollenvergleich(spieler),
        minutenmodell=True,
        profile=matchup.profile(spieler),
        teamform=gesamt.teamform(daten),
        stand=max(tag for _, tag in daten),
        zusatz=zusatz,
        lauf=jetzt.isoformat(),
        meldung="",
    )
    monat = jetzt.strftime("%Y-%m")
    if h.get("monat") != monat:
        h.update(monat=monat, rest=500)

    try:
        spiele = sorted(api(h), key=lambda s: s["commence_time"])
        planen(h, spiele, spieltag(jetzt) + timedelta(days=1))
        if not h.get("nbaDE"):
            # Bereits ausgewählte alte Angebote weiter für das Wettkonto abrechnen.
            alt = [t for t in tipps if datetime.fromisoformat(t["zeit"])>jetzt]
            h["altDE"] = [{k:t[k] for k in ("spiel","zeit","teams","id","markt","name","team") if k in t} for t in alt]
            tipps[:] = [t for t in tipps if datetime.fromisoformat(t["zeit"])<=jetzt]
            for t in alt:
                h.get("abfragen",{}).pop(t["spiel"],None)
            for feld in ("gesamt","strategien"):
                h[feld]={k:v for k,v in h.get(feld,{}).items() if datetime.fromisoformat(v["zeit"])<=jetzt}
            h["nbaDE"]=True
        abgefragt = h.setdefault("abfragen", {})
        offen = []
        for s in spiele:
            start = datetime.fromisoformat(s["commence_time"])
            if (start > jetzt + timedelta(minutes=5) and spieltag(start) == spieltag(jetzt)
                    and s["id"] not in abgefragt):
                offen.append(s)
        heute = str(spieltag(jetzt))
        if h.get("ddTag") != heute:
            h.update(ddTag=heute, ohneDD=[])
        weitere, tage = monatsplan(h, jetzt, len(offen)) if offen and h["rest"] >= 2 else (0, 0)
        budget = dd_budget(h["rest"], len(offen), weitere, tage)
        deutsche = nba_de.laden(h,offen,jetzt)
        h["deGesamt"] = {sid:[dict(title=b["title"],markets=[m for m in b["markets"] if m["key"]=="totals"])
                              for b in books] for sid,books in deutsche.items()}
        for i, s in enumerate(offen):
            # Den letzten Credit für die gemeinsame Gesamtpunkte-Abfrage freihalten.
            if h["rest"] < 2:
                h["meldung"] = "Monatsguthaben für weitere Spielerquoten zu niedrig. Auswahl unvollständig."
                break
            mit_dd = i < budget and h["rest"] > 1 + tage + weitere + len(offen) - i
            books = deutsche.get(s["id"],[])
            if any(m["key"]=="player_points" for b in books for m in b["markets"]):
                event = dict(s,bookmakers=[dict(title=b["title"],markets=[m for m in b["markets"] if m["key"]!="totals"]) for b in books])
                mit_dd = any(m["key"]=="player_double_double" for b in books for m in b["markets"])
            else:
                event = api(h, "/"+s["id"]+"/odds", bookmakers=ANBIETER,
                            markets="player_points,player_double_double" if mit_dd else "player_points",
                            oddsFormat="decimal")
            abgefragt[s["id"]] = str(jetzt.date())
            if not mit_dd:
                h["ohneDD"].append(s["away_team"] + " – " + s["home_team"])
            neu = list(analysieren(event, spieler, jetzt))
            print("Zugeordnete Angebote", len(neu))
            tipps.extend(neu)
    except Exception as e:
        print("Quotenabruf", type(e).__name__, getattr(e, "code", ""))
        h["meldung"] = "Quotenabruf unvollständig. Gespeicherte Daten sichtbar."
    DATEI.write_text(
        json.dumps(h, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )


def ausfallvergleich(h):
    """Gleiche Linie und Gegner, ohne die zusätzliche Gewichtung der Ausfälle."""
    for t in h.get("tipps", []):
        m = t.get("modell")
        if not m or not m.get("stars") or t["zeit"] <= h["lauf"]:
            continue
        basis = m["minutenwert"]
        if t.get("matchup"):
            neutral = matchup.prognose(dict(t, modell={"wert": basis}),
                                      h["spieler"][t["id"]], {}, h.get("profile"))
            if not neutral:
                continue
            basis = neutral["wert"]
        t["ohneAusfallgewicht"] = basis


def abstandsfilter_sichern(tipps, jetzt):
    """Je Filter und Spieler die größte günstige Differenz bis Spielbeginn."""
    vorher, auswahl = [], {}
    for t in tipps:
        if datetime.fromisoformat(t["zeit"]) <= jetzt:
            continue
        vorher.append((t, t.pop("abstandsfilter", None)))
        m = t.get("matchup") or {}
        if (t["markt"] not in ("Über", "Unter") or m.get("punkte") is None
                or not t.get("kurse") or not t.get("linie") or "wert" in t):
            continue
        q = max(t["kurse"].values())
        delta = round(m["punkte"] - t["linie"], 10)
        if t["markt"] == "Über":
            if (not 1.80 <= q <= 1.85 or delta < 0 or m.get("defense") is None
                    or m.get("liga") is None or m["defense"] <= m["liga"]):
                continue
            codes = "AB" if delta >= 1 else "B"
        else:
            delta = -delta
            if not (1.70 <= q <= 2.20 and delta >= 1.29 and delta*10 >= t["linie"]):
                continue
            codes = "C"
        for code in codes:
            key = t["spiel"], t["id"], code
            if key not in auswahl or (delta, q) > auswahl[key][0]:
                auswahl[key] = (delta, q), t
    for (_, _, code), (_, t) in auswahl.items():
        t.setdefault("abstandsfilter", []).append(code)
    return any(alt != t.get("abstandsfilter") for t, alt in vorher)


def rollenvarianten(t):
    if not t.get("goldBasis"):
        return []
    namen = ["A"]
    wert = (t.get("offensive") or {}).get("rolle")
    if wert is not None and t["linie"] <= 1.72*t["matchup"]["wuerfe"]:
        if wert >= 40:
            namen.append("B")
        if wert >= 100/max(t["kurse"].values())+5:
            namen.append("C")
    return namen


def bestfilter_sichern(h, archiv, jetzt):
    """Wie im Reiter Bester Filter nur vor Spielbeginn die Auswahl aktualisieren."""
    bericht = h.get("einsatz", {}).get("stand")
    frisch = bericht and (jetzt - datetime.fromisoformat(bericht)).total_seconds() <= 14400
    auswahl, kommende = {}, []
    for index, t in enumerate(archiv + h.get("tipps", [])):
        if t["markt"] != "Über":
            continue
        if index >= len(archiv):
            start = datetime.fromisoformat(t["zeit"])
            if start > jetzt:
                kommende.append(t)
                if not frisch:
                    continue
            if (not h.get("gold", {}).get(t["spiel"], {}).get(t["id"])
                    or not t.get("stand") or datetime.fromisoformat(t["stand"]) >= start):
                continue
        m = t.get("matchup") or {}
        w = m.get("wuerfe")
        if w is None or not t.get("kurse"):
            continue
        q = max(t["kurse"].values())
        v = t.get("vergleich", h.get("goldForm", {}).get(t["spiel"], {}).get(t["id"], []))
        rang = (m.get("wert"), m.get("abstand"))
        for plus, von, bis, limit in [(2, 2.30, float("inf"), 18), (3, 1.70, 1.85, 12), (5, 1.70, 1.85, 13)]:
            if w >= limit or not von <= q < bis or not any(
                    x["minuten"] >= plus and x["punkte"] >= plus for x in v):
                continue
            key = t["spiel"], t["id"], plus
            if key not in auswahl or rang > auswahl[key][0]:
                auswahl[key] = rang, t, q, v

    # Eine Linie kann mehrere Goldstrategien erfüllen. Nur einmal abrechnen.
    basis = {}
    gold_basis = {}
    gold172 = {}
    for (_, _, plus), (_, t, q, v) in auswahl.items():
        strategie = {2: "Gold A", 3: "Gold B", 5: "Gold C"}[plus]
        gold_basis.setdefault(id(t), []).append(strategie)
        # Wie im Zonen-Rücktest nur vollständige Prognosen. Die Abwehr
        # muss bei diesen drei Varianten nicht unterdurchschnittlich sein.
        profil = h.get("wurfkarten", {}).get(t["spiel"] + "|" + t["id"], {})
        if ("wurf" in profil and "mit" in profil and t.get("zonenwerte")
                and t["linie"] <= 1.72 * t["matchup"]["wuerfe"]):
            gold172.setdefault(id(t), []).append(strategie)
        m = t["matchup"]
        if m.get("defense") is None or m.get("liga") is None or m["defense"] <= m["liga"]:
            continue
        eng = m["wuerfe"] >= 7 and q < 2.75 and any(
            x["minuten"] >= 4 and x["punkte"] >= 3 for x in v)
        basis[id(t)] = t, q, eng
    varianten = []
    for eng in (False, True):
        for faktor in (0, 1.75, 1.70):
            name = ("Eng" if eng else "Abwehr") + (" · %.2f" % faktor if faktor else " · ohne Wurffilter")
            passend = {k for k, (t, q, enger) in basis.items() if (not eng or enger)
                       and (not faktor or t["linie"] <= faktor * t["matchup"]["wuerfe"])}
            netto = anzahl = 0
            for k in passend:
                t, q, _ = basis[k]
                if t.get("wert") in (None, t["linie"]) or datetime.fromisoformat(t["zeit"]) > jetzt:
                    continue
                netto += 5 * int(q * 100 + 0.5) - 500 if t["wert"] > t["linie"] else -500
                anzahl += 1
            varianten.append(((netto, anzahl), name.replace(".", ","), passend))
    _, name, passend = max(varianten, key=lambda x: x[0])
    geaendert = False
    for t in kommende:
        for feld, treffer in (("goldBasis", gold_basis), ("gold172", gold172)):
            strategien = treffer.get(id(t))
            if t.get(feld) != strategien:
                geaendert = True
                if strategien:
                    t[feld] = strategien
                else:
                    t.pop(feld, None)
        varianten = rollenvarianten(t)
        if t.get("rolleABC", []) != varianten:
            geaendert = True
            if varianten:
                t["rolleABC"] = varianten
            else:
                t.pop("rolleABC", None)
        neu = name if id(t) in passend else None
        if t.get("bestfilter") != neu:
            geaendert = True
            if neu:
                t["bestfilter"] = neu
            else:
                t.pop("bestfilter", None)
    plaetze = gold_plaetze(h["tipps"], jetzt)
    return zukunft_sichern(kommende, basis, jetzt) or plaetze or geaendert


def zukunft_sichern(kommende, basis, jetzt):
    """Version 1 ab dem US-Spieltag 30.12.2026. Nur noch nicht gestartete Linien."""
    neu = False
    for t in kommende:
        start = datetime.fromisoformat(t["zeit"])
        if start <= jetzt or spieltag(start).isoformat() < "2026-12-30":
            continue
        stand = None
        if t.get("goldBasis"):
            q = max(t["kurse"].values())
            gruppen = ["gold"]
            for n in (5, 6):
                if t.get("goldPlatz", 7) <= n:
                    gruppen.append("top" + str(n))
            if t.get("gold172"):
                p = t["zonenwerte"][3]
                if p >= 40:
                    gruppen.append("p40")
                if p >= 100/q:
                    gruppen.append("p0")
                if p >= 100/q + 5:
                    gruppen.append("p5")
            if id(t) in basis:
                gruppen.append("abwehr")
                if basis[id(t)][2]:
                    gruppen.append("eng")
            stand = {"gruppen": gruppen, "quote": q}
        if t.get("zukunft1") != stand:
            neu = True
            if stand:
                t["zukunft1"] = stand
            else:
                t.pop("zukunft1", None)
    return neu


def gold_plaetze(tipps, jetzt):
    """Gestartete Wetten behalten ihren Platz. Nur freie Plätze neu vergeben."""
    belegt, offen = {}, {}
    for t in tipps:
        if not (t.get("goldBasis") or t.get("goldPlatz")):
            continue
        start = datetime.fromisoformat(t["zeit"])
        tag = spieltag(start)
        if start > jetzt:
            offen.setdefault(tag, []).append(t)
        elif t.get("goldPlatz"):
            belegt.setdefault(tag, set()).add(t["goldPlatz"])
    neu = False
    for tag, liste in offen.items():
        frei = (i for i in range(1, 7) if i not in belegt.get(tag, ()))
        for t in sorted(liste, key=lambda x: (max(x["kurse"].values()), x.get("name", ""), x["linie"])):
            platz = next(frei, None) if t.get("goldBasis") else None
            if t.get("goldPlatz") != platz:
                neu = True
                if platz:
                    t["goldPlatz"] = platz
                else:
                    t.pop("goldPlatz", None)
    return neu


def spielplan_design(html, teams):
    # Auch gespeicherte Seiten erhalten genau eine aktuelle Fassung.
    html = re.sub(r'<!-- spielplan -->.*?<!-- /spielplan -->', '', html, flags=re.S)
    wappen = {t["name"]: str(i) for i, t in teams.items() if str(i).isdigit() and t.get("name")}
    stil = Path("spielplan.css").read_text(encoding="utf8")
    skript = Path("spielplan.js").read_text(encoding="utf8").replace(
        "WAPPEN_JSON", json.dumps(wappen).replace("<", "\\u003c"))
    html = html.replace("let bewegt=!reduziert.matches;", "const bewegt=true;")
    html = html.replace("bewegung.onclick=()=>{bewegt=!bewegt;modus()};", "bewegung.hidden=true;")
    paket = f"<!-- spielplan --><style>{stil}</style><script>{skript}</script><!-- /spielplan -->"
    return html.replace("</body>", paket + "</body>", 1)


def bauen(nur_nba, nur_design=False):
    from app import STIL
    ziel = Path("public")
    ziel.mkdir(exist_ok=True)
    index = ziel / "index.html"
    html = (
        abruf("https://obscurusobi.github.io/tore-filter/")
        if nur_nba
        else index.read_text(encoding="utf8")
    )
    if 'id="t-aktuell"' not in html or "</html>" not in html:
        raise ValueError("Fußballseite nicht vollständig")
    if 'href="nba.html"' not in html:
        html = html.replace(
            "</h1>",
            '</h1><a style="color:var(--chart-1);font-weight:bold;display:inline-block;padding:10px 0" href="nba.html">Basketball · NBA →</a>',
            1,
        )
    # Auch bei reinen Designläufen die vorhandenen Fußballspiele behalten.
    stil = Path("uebersicht.css").read_text(encoding="utf-8-sig")
    html = re.sub(r'<style id="uebersicht">.*?</style>', '', html, flags=re.S)
    html = html.replace("</head>", f'<style id="uebersicht">{stil}</style></head>', 1)
    if nur_design and 'class="analysen"' not in html:
        # Der ältere Seitenstand enthält die Zusatzanalysen vor dem Diagramm.
        start = html.index('id="t-auswertung">') + len('id="t-auswertung">')
        diagramm = html.index('<div class="meta">Letzte 8 Wochen', start)
        ende = html.index('</div><footer>', diagramm)
        html = (html[:start] + html[diagramm:ende]
                + '<h2 class="analysen">Weitere Analysen</h2>'
                + html[start:diagramm] + html[ende:])
    # Auch gespeicherte Seiten erhalten dieselbe Anordnung wie ein neuer Lauf.
    if nur_nba:
        # Vorschau und Quotenstand beibehalten, Bilanzen aus dem aktuellen Verlauf
        # erzeugen. So kann auch eine zwischengespeicherte Seite keine Ergebnisse zurücksetzen.
        # Bestehende Spielkarten behalten, aber ihre Klicks dürfen den Tag nicht zurücksetzen.
        html = html.replace("document.querySelectorAll('[data-art]')",
                            "document.querySelectorAll('button[data-art]')")
        from app import laden, seite
        neu = seite([], 0, "", laden())
        marke = '<div class="tab" hidden id="t-kombis">'
        html = html[:html.index(marke)] + neu[neu.index(marke):neu.index("<footer>")] + html[html.index("<footer>"):]
    ansicht = Path("auswertung.js").read_text(encoding="utf-8-sig")
    html = re.sub(r'<script id="auswertungsansicht">.*?</script>', '', html, flags=re.S)
    html = html.replace("</body>", f'<script id="auswertungsansicht">{ansicht}</script></body>', 1)
    import app
    import fussballtest
    html = re.sub(r"<!-- fussballtest -->.*?<!-- /fussballtest -->", "", html, flags=re.S)
    position = html.index('id="t-ergebnisse">') + len('id="t-ergebnisse">')
    html = html[:position] + fussballtest.ansicht(app.laden(),app) + html[position:]
    html = spielplan_design(html, app.laden().get("teams", {}))
    index.write_text(html, encoding="utf8")
    h = json.loads(DATEI.read_text(encoding="utf8")) if DATEI.exists() else {}
    historie = json.loads(Path("data/nba-ruecktest.json").read_text(encoding="utf8"))
    archiv = json.loads(Path("data/dunk.json").read_text(encoding="utf8"))
    for linien in archiv["spiele"].values():
        historie.extend(linien)
    if nur_nba and not nur_design:
        try:
            aktualisieren(h, datetime.now(timezone.utc))
        except Exception as e:
            if not DATEI.exists():
                raise
            h = json.loads(DATEI.read_text(encoding="utf8"))
            h["meldung"] = "Aktualisierung fehlgeschlagen. Letzter verfügbarer Stand."
            print("::warning::NBA-Daten", type(e).__name__)
    if (nur_nba and not nur_design) or "--einsatz" in sys.argv:
        if "profile" not in h:
            try:
                daten, _ = statistik(datetime.now(timezone.utc))
                personen = gruppen(daten)
                h["rollen"] = rollenvergleich(personen)
                h["profile"] = matchup.profile(personen)
                for pid,p in h["spieler"].items():
                    minuten = {tuple(r[:3]):r[8:] for r in personen.get(pid,{}).get("tage",[])}
                    for r in p["tage"]:
                        if tuple(r[:3]) in minuten:
                            r[8:] = minuten[tuple(r[:3])]
                h["minutenmodell"] = True
            except Exception as e:
                print("Minuten fehlen", type(e).__name__)
        if nur_nba and not nur_design:
            gesamt.laden(h,datetime.now(timezone.utc),sys.modules[__name__])
        pulse_nba.aktualisieren(h, datetime.now(timezone.utc), sys.modules[__name__])
        gold_vorher = dict(h.get("gold", {}))
        pruefe_einsaetze(h, datetime.now(timezone.utc))
        nba_kalibrierung.berechnen(historie, h["tipps"], datetime.now(timezone.utc))
        gesamt.rechnen(h,datetime.now(timezone.utc))
        spielerergebnisse(h, datetime.now(timezone.utc))
        gesamt.strategien(h,datetime.now(timezone.utc),sys.modules[__name__])
        DATEI.write_text(json.dumps(h, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    gold_archiv = json.loads(Path("data/gold-archiv.json").read_text(encoding="utf8"))
    jetzt = datetime.now(timezone.utc)
    neu_berechnen = bool(h.get("tipps")) and (not nur_design or "--einsatz" in sys.argv or "wurfAbruf" not in h or h.get("offensiveVersion") != 2 or "tabSpiele" not in h or not h.get("wurfOrte") or not h.get("gegnerOrte") or not h.get("duellBasis"))
    if neu_berechnen:
        wurfzonen.aktualisieren(h, jetzt, abruf)
        nba_duell.aktualisieren(h, jetzt)
    # Rohdaten nur für sportliche Prognosen, nie für Renditen.
    sauber = nba_tabelle.bereinigt(gold_archiv["tipps"])
    geaendert = bestfilter_sichern(h, sauber, jetzt)
    rollenwerte = json.loads(Path("data/offensive-test.json").read_text(encoding="utf8"))
    kal_test, parameter = rollen_kalibrierung.ruecktest(gold_archiv["tipps"], rollenwerte)
    if rollen_kalibrierung.sichern(h.get("tipps", []), jetzt, parameter):
        geaendert = True
    if "--einsatz" in sys.argv and os.environ.get("THE_ODDS_API_KEY"):
        try:
            kursverlauf.speichern(h, sys.modules[__name__], gold_vorher)
        except Exception as exc:
            print("::warning::Quotenvergleich nicht verfügbar", type(exc).__name__)
    if abstandsfilter_sichern(h.get("tipps", []), datetime.now(timezone.utc)):
        geaendert = True
    if nba_minuten.aktualisieren(h, datetime.now(timezone.utc), historie):
        geaendert = True
    if nba_value.sichern(h, datetime.now(timezone.utc)):
        geaendert = True
    if geaendert or neu_berechnen:
        DATEI.write_text(json.dumps(h, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    # Bereits gespeicherte Spiele vor dem nächsten Statistikabruf ergänzen.
    if any("varianten" not in l for s in h.get("gesamt",{}).values()
           if datetime.fromisoformat(s["zeit"])>datetime.now(timezone.utc) for l in s["linien"]):
        daten={(pid,r[0]):[p["name"],*r[1:]] for pid,p in h["spieler"].items() for r in p["tage"]}
        for team,rows in gesamt.teamform(daten).items():
            for r in rows:
                for alt in h.get("teamform",{}).get(team,[]):
                    if alt["tag"]==r["tag"] and alt["spieler"]==r["spieler"]:
                        alt.update({k:r[k] for k in ("versuche","treffer3","trefferFrei")})
        gesamt.rechnen(h,datetime.now(timezone.utc))
    h.pop("deKatalog",None)
    h.pop("teamform",None)
    h.pop("wurfBasis", None)
    h.pop("duellBasis", None)
    h["volumenTest"] = json.loads(Path("data/volumen-test.json").read_text(encoding="utf8"))
    h["offensiveTest"] = rollenwerte
    h["kalTest"] = kal_test
    h["rotationTest"] = json.loads(Path("data/rotation-test.json").read_text(encoding="utf8"))
    h["zonenTest"] = json.loads(Path("data/zonen-test.json").read_text(encoding="utf8"))
    for name in ("neu","vorjahr","januar"):
        h[name]=json.loads(Path("data/gesamt-"+name+".json").read_text(encoding="utf8"))
    h["gesamttest"]=json.loads(Path("data/gesamt-test.json").read_text(encoding="utf8"))
    h["profilCPlus"] = json.loads(Path("data/profil-c-plus.json").read_text(encoding="utf8"))
    h["profilCAlt"] = json.loads(Path("data/profil-c-2425.json").read_text(encoding="utf8"))
    h.pop("tabSpiele", None)
    h["tabTest"] = json.loads(Path("data/tabellentest.json").read_text(encoding="utf8"))
    h["goldArchiv"] = dict(tipps=sauber, entfernt=len(gold_archiv["tipps"])-len(sauber))
    h["profilCArchiv"] = json.loads(Path("data/profil-c-archiv.json").read_text(encoding="utf8"))
    h["profilCVorsaison"] = json.loads(Path("data/profil-c-2526.json").read_text(encoding="utf8"))
    h["profilCZusatz"] = json.loads(Path("data/profil-c-zusatz.json").read_text(encoding="utf8"))
    h["ruecktest"] = historie
    nba_kalibrierung.berechnen(historie, h.get("tipps", []))
    inhalt = Path("nba.html").read_text(encoding="utf-8-sig")
    inhalt = inhalt.replace("/* FUSSBALL_STIL */", STIL)
    inhalt = inhalt.replace("/* GESAMT */", Path("gesamt.js").read_text(encoding="utf-8-sig"))
    inhalt = inhalt.replace("/* VALUE */", Path("value.js").read_text(encoding="utf-8-sig"))
    inhalt = inhalt.replace("/* VALIDIERUNG */", Path("validierung.js").read_text(encoding="utf-8-sig"))
    inhalt = inhalt.replace("/* WURFZONEN */", Path("wurfzonen.js").read_text(encoding="utf-8-sig"))
    inhalt = inhalt.replace("/* KURSVERLAUF */", Path("kursverlauf.js").read_text(encoding="utf-8-sig"))
    inhalt = inhalt.replace("/* RISIKO */", Path("risiko.js").read_text(encoding="utf8"))
    if h.get("plan"):
        h["plan"]["ab"] = abruf_ab(h["plan"]).isoformat()
    # Kleine Datei für wartende Browser, ohne erneuten Abruf der gesamten Seite.
    letzter_start = max((datetime.fromisoformat(t["zeit"]).timestamp()
                         for t in h.get("tipps", [])), default=0)
    ausfallvergleich(h)
    geprueft = h.get("einsatz", {}).get("geprueft")
    # Auch neue Endstände ohne geänderten Verletzungsbericht melden.
    h["abgerechnet"] = sum("wert" in t for t in h.get("tipps", []) + value_eintraege(h, vergleich=False))
    stand = dict(lauf=h.get("lauf"), letzterStart=letzter_start * 1000, geprueft=geprueft,
                 abgerechnet=h["abgerechnet"])
    (ziel / "nba-stand.json").write_text(json.dumps(stand), encoding="utf8")
    if geprueft:
        # Nur die seit dem Tagesabruf relevanten Angebote, ohne Rücktestarchive.
        daten = {k: h.get(k, {}) for k in ("einsatz", "gold", "goldForm", "gesamt", "strategien", "wurfkarten", "wurfOrte", "gegnerOrte")}
        ab = datetime.fromisoformat(h["lauf"])
        daten["kursverlauf"] = {sid: h["kursverlauf"][sid] for sid in
                                {t["spiel"] for t in h["tipps"] if datetime.fromisoformat(t["zeit"]) > ab}
                                if sid in h.get("kursverlauf", {})}
        daten.update({k:h.get(k,{}) for k in ("heatA","heatB","heatC","heatD","heatE","heatF","heatG","heatH","heatI","heatJ","heatK","heatL","heatM","heatN")})
        daten["heatLive"]=h.get("heatLive",[])
        daten.update({k:h.get(k,{}) for k in ("altA","altB","altC","multiA","multiB","multiC","multiD","multiPlan","multiPlanD")})
        daten.update(alternativenArchiv=h.get("alternativenArchiv",{}), valueB=h.get("valueB", {}), valueC=h.get("valueC", {}), fehlerArchiv=h.get("fehlerArchiv", {}), fehlerLive=h.get("fehlerLive", []), valueA=h.get("valueA", {}), valueLive=h.get("valueLive", []), valueArchiv=h.get("valueArchiv", {}))
        daten.update(kursAb=h.get("kursAb"), rest=h.get("rest"), lauf=h["lauf"], abgerechnet=h["abgerechnet"], tipps=[t for t in h["tipps"] if datetime.fromisoformat(t["zeit"]) > ab])
        # Verspätete Endstände älterer Goldwetten können die Rangfolge verändern.
        daten["goldErgebnisse"] = {}
        for t in h["tipps"]:
            if (t.get("markt") == "Über" and "wert" in t and
                    h.get("gold", {}).get(t["spiel"], {}).get(t["id"])):
                daten["goldErgebnisse"].setdefault(t["spiel"], {})[t["id"]] = t["wert"]
        (ziel / "nba-live.json").write_text(
            json.dumps(daten, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    (ziel / "nba.html").write_text(
        inhalt.replace("DATEN_JSON", json.dumps(h).replace("<", "\\u003c")),
        encoding="utf8",
    )


if __name__ == "__main__":
    if "--pruefen" in sys.argv:
        h = json.loads(DATEI.read_text(encoding="utf8"))
        jetzt = datetime.now(timezone.utc)
        if not 6 <= jetzt.hour < 12 and faellig(h, jetzt):
            print("start=nba")
        elif einsatz_faellig(h, jetzt) or kursverlauf.faellig(h, jetzt) or pulse_nba.faellig(h, jetzt):
            print("start=einsatz")
        elif ergebnisse_offen(h, jetzt):
            print("start=ergebnisse")
        else:
            print("start=pause")
    elif "--ergebnisse" in sys.argv:
        h = json.loads(DATEI.read_text(encoding="utf8"))
        jetzt = datetime.now(timezone.utc)
        vorher = json.dumps(h)
        spielerergebnisse(h, jetzt)
        gesamt.strategie_ergebnisse(h.get("strategien", {}), jetzt, sys.modules[__name__])
        if json.dumps(h) != vorher:
            DATEI.write_text(json.dumps(h, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
            bauen(True, True)
    else:
        if "--plan" in sys.argv:
            h = json.loads(DATEI.read_text(encoding="utf8"))
            tag = spieltag(datetime.fromisoformat(h["lauf"])) + timedelta(days=1)
            planen(h, api(h), max(tag, spieltag(datetime.now(timezone.utc))))
            DATEI.write_text(json.dumps(h, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
        design = any(x in sys.argv for x in ("--design", "--plan", "--einsatz"))
        bauen("--nba" in sys.argv or design, design)
