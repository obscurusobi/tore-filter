"""Gegnerstärke vor Anpfiff und tatsächliche Zwei-Tore-Führungen."""
import csv
import json
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from html import escape as e
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
ARCHIV = Path(__file__).with_name("data") / "openliga.csv"
LIGEN = {"bl1": ("Bundesliga", 306, 2023), "bl2": ("2. Bundesliga", 306, 2023),
         "bl3": ("3. Liga", 380, 2024)}
FELDER = "saison id anstoss heim_id gast_id heim gast h g folge minuten pause".split()
# Vorab gesetzte Testannahmen. Ein Sieg ergibt drei Punkte, ein Remis einen.
FORM = 20
MIN_FORM = 10
ABSTAND = Fraction(4, 10)
MIN_GRUPPE = 6
VORTEIL = Fraction(3, 10)
TEST_AB = 2023


def torfolge(tore, ende):
    """H/G in Torreihenfolge, ? bei einem Widerspruch. 0:0 ist kein Tor."""
    staende = [(t.get("scoreTeam1"), t.get("scoreTeam2")) for t in tore]
    if any(type(x) is not int or x < 0 for paar in staende for x in paar):
        return "?"
    folge = ""
    a = b = 0
    for x, y in sorted(staende, key=sum):
        if (x, y) == (0, 0):
            continue
        if (x-a, y-b) not in ((1, 0), (0, 1)):
            return "?"
        folge += "H" if x > a else "G"
        a, b = x, y
    return folge if (a, b) == ende else "?"


def torminuten(tore, folge):
    """Ohne sichere Zuordnung keine Zeitangabe. Die Torfolge bleibt separat nutzbar."""
    if folge == "?":
        return "?"
    minuten = [t.get("matchMinute") for t in sorted(tore, key=lambda x: x["scoreTeam1"] + x["scoreTeam2"])
               if t["scoreTeam1"] or t["scoreTeam2"]]
    if (len(minuten) != len(folge) or any(type(x) is not int or not 1 <= x <= 120 for x in minuten)
            or minuten != sorted(minuten)):
        return "?"
    return ";".join(map(str, minuten))


def pausenstand(ergebnisse, folge):
    """Anzahl Tore vor der Pause, einschließlich Nachspielzeit."""
    staende = [x for x in ergebnisse if x.get("resultTypeKind") == "HalfTime"]
    if len(staende) != 1 or folge == "?":
        return "?"
    h, g = (staende[0].get(k) for k in ("pointsTeam1", "pointsTeam2"))
    if any(type(x) is not int or x < 0 for x in (h, g)):
        return "?"
    teil = folge[:h+g]
    return str(h+g) if (teil.count("H"), teil.count("G")) == (h, g) else "?"


def normalisieren(spiele, jahr):
    for m in spiele:
        heim, gast = m["team1"], m["team2"]
        h = g = folge = minuten = pause = ""
        if m["matchIsFinished"]:
            ende = next(x for x in m["matchResults"] if x.get("resultTypeKind") == "After90Minutes")
            h, g = ende["pointsTeam1"], ende["pointsTeam2"]
            if any(type(x) is not int or x < 0 for x in (h, g)):
                raise ValueError("Ungültiges Ergebnis")
            tore = m.get("goals") or []
            folge = torfolge(tore, (h, g))
            minuten = torminuten(tore, folge)
            pause = pausenstand(m["matchResults"], folge)
        yield dict(zip(FELDER, map(str, (jahr, m["matchID"], m["matchDateTimeUTC"],
                                         heim["teamId"], gast["teamId"], heim["teamName"],
                                         gast["teamName"], h, g, folge, minuten, pause))))


def pfad(liga):
    return ARCHIV if liga == "bl1" else ARCHIV.with_name(f"openliga-{liga}.csv")


def laden(liga="bl1"):
    with pfad(liga).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def speichern(daten, liga="bl1"):
    tmp = pfad(liga).with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FELDER, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(daten, key=lambda x: (x["anstoss"], x["id"])))
    tmp.replace(pfad(liga))


def aktualisieren():
    heute = datetime.now(BERLIN)
    jahr = heute.year - int(heute.month < 7)
    for liga, (name, anzahl, _) in LIGEN.items():
        try:
            alt = laden(liga)
            with urllib.request.urlopen(f"https://api.openligadb.de/getmatchdata/{liga}/{jahr}", timeout=30) as r:
                neu = list(normalisieren(json.load(r), jahr))
            fertig = {x["id"] for x in alt if x["saison"] == str(jahr) and x["h"]}
            if (len({x["id"] for x in neu}) != anzahl or len(neu) != anzahl or
                    not fertig.issubset({x["id"] for x in neu if x["h"]})):
                raise ValueError("Unvollständige Spielzeit")
            for x in neu:
                dt = datetime.fromisoformat(x["anstoss"].replace("Z", "+00:00"))
                if dt.tzinfo is None or dt.year not in (jahr, jahr+1):
                    raise ValueError("Anstoßzeit außerhalb der Spielzeit")
            speichern([x for x in alt if x["saison"] != str(jahr)] + neu, liga)
            print("OpenLigaDB | Aktualisiert:", name, jahr)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, StopIteration, AttributeError) as fehler:
            print(f"::warning::OpenLigaDB {name} nicht aktualisiert, Archiv bleibt erhalten:", type(fehler).__name__)


def vergleich(form, gruppen, team, gegner):
    if min(len(form[team]), len(form[gegner])) < MIN_FORM:
        return None
    def punkte(t):
        letzte = form[t][-FORM:]
        return Fraction(sum(letzte), len(letzte))
    p, q = punkte(team), punkte(gegner)
    if q - p < ABSTAND:
        return None
    reihe = gruppen[team][-50:]
    stark = [x for art, x in reihe if art == "stark"]
    schwach = [x for art, x in reihe if art == "schwach"]
    genug = min(len(stark), len(schwach)) >= MIN_GRUPPE
    besser = genug and Fraction(sum(stark), len(stark)) - Fraction(sum(schwach), len(schwach)) >= VORTEIL
    return dict(p=float(p), q=float(q), stark=stark, schwach=schwach, genug=genug, passt=besser)


def untersuchen(daten, jetzt, test_ab=TEST_AB):
    """Tagesweise auswerten. Vorherige Gegner behalten ihre damalige Stärke."""
    punkte = defaultdict(list)
    historisch, vorschau = [], []
    def zeit(m):
        return datetime.fromisoformat(m["anstoss"].replace("Z", "+00:00")).astimezone(BERLIN)
    for tag, spiele in groupby(sorted(daten, key=lambda x: (zeit(x), x["id"])), key=lambda m: zeit(m).date()):
        nachtrag = []
        for m in spiele:
            dt = zeit(m)
            if dt > jetzt + timedelta(days=14):
                continue
            fertig = bool(m["h"]) and dt < jetzt
            if not fertig and dt <= jetzt:
                continue
            a, b = m["heim_id"], m["gast_id"]
            form, gruppen = {}, {}
            for team in (a, b):
                form[team] = [p for t, _, p in punkte[team] if (tag-t).days <= 365]
                gruppen[team] = [(art, p) for t, art, p in punkte[team] if (tag-t).days <= 730]
            heim = vergleich(form, gruppen, a, b)
            gast = vergleich(form, gruppen, b, a)
            if fertig:
                diff = int(m["h"]) - int(m["g"])
                nachtrag.extend([(a, "stark" if heim else "schwach" if gast else "-", 3 if diff>0 else int(diff==0)),
                                 (b, "stark" if gast else "schwach" if heim else "-", 3 if diff<0 else int(diff==0))])
            if not (heim or gast) or int(m["saison"]) < test_ab:
                continue
            fall = dict(heim or gast, zeit=dt, team=m["heim" if heim else "gast"],
                        gegner=m["gast" if heim else "heim"], ort="Heim" if heim else "Auswärts", id=m["id"])
            if not fertig:
                if not m["h"]:
                    vorschau.append(fall)
                continue
            if m["folge"] == "?":
                continue
            fall.update(ereignisse(m, bool(heim)))
            historisch.append(fall)
        for team, art, p in nachtrag:
            punkte[team].append((tag, art, p))
    return historisch, vorschau


def bilanz(faelle):
    siege = sum(x["sieg"] for x in faelle)
    fuehrung = sum(x["fuehrung"] for x in faelle)
    extra = sum(x["fuehrung"] and not x["sieg"] for x in faelle)
    return siege, fuehrung, extra


def fortschreiben(h, vorschau, daten, jetzt):
    """Echte Vorab-Beobachtungen werden nie aus historischen Treffern erzeugt."""
    archiv = h.setdefault("aussenseiter", {})
    for x in vorschau:
        if x["passt"] and x["zeit"] > jetzt:
            archiv.setdefault(x["id"], dict(x, zeit=x["zeit"].isoformat(), stand=jetzt.isoformat()))
    for m in daten:
        fall = archiv.get(m["id"])
        if not fall or not m["h"] or m["folge"] == "?":
            continue
        dt = datetime.fromisoformat(m["anstoss"].replace("Z", "+00:00"))
        if datetime.fromisoformat(fall["stand"]) < dt < jetzt:
            fall.update(ereignisse(m, fall["ort"] == "Heim"))


def ereignisse(m, heim):
    saldo = maximum = 0
    for tor in m["folge"]:
        saldo += 1 if tor == ("H" if heim else "G") else -1
        maximum = max(maximum, saldo)
    return dict(sieg=saldo>0, fuehrung=maximum>=2,
                ende=f'{m["h"]}:{m["g"]}' if heim else f'{m["g"]}:{m["h"]}')


def textzahl(zahl):
    return f"{zahl:.2f}".replace(".", ",")


def mittel(werte):
    return f'{textzahl(sum(werte)/len(werte))} ({len(werte)})' if werte else "– (0)"


def zeile(x):
    zeit = x["zeit"] if isinstance(x["zeit"], datetime) else datetime.fromisoformat(x["zeit"])
    if "ende" in x:
        status = x["ende"] + (" · Zwei-Tore-Führung" if x["fuehrung"] else "")
    else:
        status = "Kandidat" if x["passt"] else ("Kein Treffer" if x["genug"] else "Zu wenig Daten")
    return (f'<p><small>{zeit:%d.%m.%Y %H:%M} · {x["ort"]}</small><br>'
            f'<b>{e(x["team"])}</b> gegen {e(x["gegner"])} · {status}<br>'
            f'<small>Form {textzahl(x["p"])} / {textzahl(x["q"])} · Punkte gegen stärkere Teams '
            f'{mittel(x["stark"])} · gegen schwächere {mittel(x["schwach"])}</small></p>')


def ergebnisblock(name, faelle):
    n = len(faelle)
    siege, zwei, extra = bilanz(faelle)
    rate = (f'{100*(siege+extra)/n:.1f} %'.replace(".", ",") if n else "–")
    return (f'<h3>{name} · {n} Spiele</h3><div class="werte"><div><span>Siege</span>{siege}</div>'
            f'<div><span>2 Tore vorn</span>{zwei}</div><div><span>Davon ohne Sieg</span>{extra}</div></div>'
            f'<p>Sieg oder Zwei-Tore-Führung · {siege+extra} von {n} ({rate})</p>')


def ansicht(h, tage, speichern=False):
    jetzt = datetime.now(BERLIN)
    daten = laden()
    faelle, kommende = untersuchen(daten, jetzt)
    kommende = [x for x in kommende if (x["zeit"].date()-jetzt.date()).days <= tage]
    if speichern:
        fortschreiben(h, kommende, daten, jetzt)
    live = list(h.get("aussenseiter", {}).values())
    auswahl = [x for x in faelle if x["passt"]]
    rest = [x for x in faelle if x["genug"] and not x["passt"]]
    zusatz = [x for x in rest if x["fuehrung"] and not x["sieg"]]
    n = sum(x["passt"] for x in kommende)
    offen = sum("ende" not in x for x in live)
    stand = max((x["anstoss"][:10] for x in daten if x["h"]), default="–")
    hinweis = ('<p class="leise">Im Archiv fehlen noch Ergebnisse. Die Vorschau kann veraltet sein.</p>'
               if any(not x["h"] and datetime.fromisoformat(x["anstoss"].replace("Z", "+00:00"))
                      < jetzt-timedelta(hours=6) for x in daten) else "")
    return (f'<details id="aussenseiter"><summary><span class="teams">Außenseiter · Bundesliga'
            f'<small>{n} Kandidaten · Zwei-Tore-Führungen</small></span><b>Details</b></summary>'
            f'<p>Ergebnisse bis {stand} · Vorschau bis {jetzt+timedelta(days=tage):%d.%m.%Y}</p>{hinweis}'
            '<p class="leise">Sportlicher Vergleich nach Punkten. Keine Siegquoten, keine Aussage zur '
            'Teilnahme an einer Buchmacheraktion oder zu einer Auszahlung.</p>'
            + ("".join(zeile(x) for x in kommende if x["passt"]) if n else '<p>Aktuell kein passender Außenseiter.</p>')
            + f'<details><summary>Geprüfte Außenseiter · {len(kommende)}<b></b></summary>'
            + "".join(zeile(x) for x in kommende) + '</details>'
            + f'<details><summary>Vorab gespeichert · {offen} offen<b></b></summary>'
            + ergebnisblock("Abgeschlossen", [x for x in live if "ende" in x])
            + "".join(zeile(x) for x in sorted(live, key=lambda x:x["zeit"], reverse=True)) + '</details>'
            + '<h2>Rücktest seit 2023/24</h2>'
            + ergebnisblock("Mit Filter", auswahl)
            + f'<details><summary>Alle {len(auswahl)} ausgewählten Spiele<b></b></summary>'
            + "".join(zeile(x) for x in reversed(auswahl)) + '</details>'
            + ergebnisblock("Übrige vergleichbare Außenseiter", rest)
            + '<details><summary>Zwei Tore vorn, aber kein Sieg · Vergleichsgruppe<b></b></summary>'
            + "".join(zeile(x) for x in reversed(zusatz)) + '</details>'
            + '<p class="leise">Ergebnisse aus Sicht des Außenseiters. Führungen und Siege können '
            'sich überschneiden. Nur Führungen ohne späteren Sieg zählen zusätzlich.</p>'
            + '<details><summary>Wie wird verglichen?<b></b></summary>'
            + '<p>Mindestens zehn, höchstens 20 frühere Ligaspiele binnen 365 Tagen bestimmen die Form. '
            'Ein Gegner gilt ab 0,40 Punkten pro Spiel mehr als stärker, ab 0,40 weniger als schwächer. '
            'Maßgeblich ist die Form vor dem jeweiligen Spieltag.</p>'
            + '<p>In den letzten 50 Ligaspielen innerhalb von 730 Tagen müssen mindestens sechs Spiele '
            'je Gruppe vorliegen. Der Außenseiter muss gegen stärkere Teams mindestens 0,30 Punkte pro '
            'Spiel mehr erzielt haben als gegen schwächere. Klammern zeigen die Spielzahl. '
            'Die Grenzen sind Testannahmen. Unvollständige Torfolgen bleiben aus der Führungsbilanz heraus. '
            'Die Vergleichsgruppe erfüllt dieselben Datenanforderungen.</p></details>'
            + '<p class="leise">Daten ab 2021/22 · <a class="hit" href="https://www.openligadb.de/">OpenLigaDB</a>'
            ' · <a class="hit" href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>'
            ' · <a class="hit" href="https://github.com/obscurusobi/tore-filter/blob/main/data/openliga.csv">'
            'Aufbereitetes Archiv</a></p></details>')


if __name__ == "__main__":
    aktualisieren()
