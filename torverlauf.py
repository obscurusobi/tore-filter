"""Ligenübergreifende Auswertung mit getrennten Teamhistorien je Spielklasse."""
import json
from collections import defaultdict, deque
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path

import aussenseiter as basis

VORLAGEN = Path(__file__).with_name("torverlauf.html")
GRENZEN = (15, 30)


def ereignisse(m, heim):
    """Erstes eigenes Tor: 0 = torlos, None = Zeit unbekannt. Nur gültige Torfolgen."""
    folge = m["folge"]
    if folge == "?":
        raise ValueError("Keine vollständige Torfolge")
    seite = "H" if heim else "G"
    erste = None
    if not folge:
        erste = 0
    elif m.get("minuten") not in (None, "", "?"):
        minuten = m["minuten"].split(";")
        if len(minuten) == len(folge):
            erste = int(minuten[folge.index(seite)]) if seite in folge else 0
    saldo = maximum = 0
    pause = m.get("pause")
    halbzeit = 0 if pause not in (None, "", "?") else None
    for nr, tor in enumerate(folge, 1):
        saldo += 1 if tor == seite else -1
        if saldo == 2 and halbzeit == 0:
            halbzeit = 1 if nr <= int(pause) else 2
        maximum = max(maximum, saldo)
    return dict(halbzeit=halbzeit, erste=erste, eroeffnet=folge.startswith(seite),
                vorne=maximum > 0, zwei=maximum >= 2, sieg=saldo > 0)


def vorher(reihe, tag):
    """Ausreichend vollständige Daten für einen Vorabvergleich, sonst keine Einstufung."""
    spiele = [x for t, x in reihe if 0 < (tag-t).days <= 365]
    minuten = [x[0] for x in spiele if x is not None and x[0] is not None]
    rueckstand = [x[1] for x in spiele if x is not None]

    return fruehe_tore(minuten, len(spiele)), anteil(rueckstand, len(spiele), bool)


def anteil(werte, gesamt, test):
    if len(werte) < basis.MIN_FORM or 5*len(werte) < 4*gesamt:
        return None
    return [sum(test(v) for v in werte), len(werte)]


def fruehe_tore(minuten, gesamt):
    return [anteil(minuten, gesamt, lambda minute: 0 < minute <= grenze) for grenze in GRENZEN]


def defensive(reihe, tag):
    """Gegentore insgesamt und Spiele mit mindestens einem frühen Gegentor."""
    spiele = [(n, minute) for t, n, minute in reihe if 0 < (tag-t).days <= 365]
    minuten = [m for _, m in spiele if m is not None]
    schnitt = sum(n for n, _ in spiele)/len(spiele) if len(spiele) >= basis.MIN_FORM else None
    return schnitt, fruehe_tore(minuten, len(spiele))


def heimfilter(heim, abstand):
    """Feste Grenze aus dem kleinsten Formbereich der Saisonanalyse."""
    return heim and 0.4 <= abstand < 0.7


def ortspunkte(reihe, tag):
    letzte = [punkte for t, punkte in reihe if 0 < (tag-t).days <= 365][-5:]
    return sum(letzte) if len(letzte) == 5 else None


def analysieren(daten, jetzt, test_ab, tage):
    """Die Stärke kommt aus Phase 5. Vorabmerkmale nutzen nur frühere Kalendertage."""
    faelle, kommende = basis.untersuchen(daten, jetzt, test_ab)
    auswahl = {x["id"]: x for x in faelle + kommende}
    vorherige = defaultdict(lambda: deque(maxlen=basis.FORM))
    ort = defaultdict(lambda: deque(maxlen=5))
    abwehr = defaultdict(lambda: deque(maxlen=basis.FORM))
    rueckblick, vorschau = [], []

    def zeit(m):
        return datetime.fromisoformat(m["anstoss"].replace("Z", "+00:00")).astimezone(basis.BERLIN)

    for tag, spiele in groupby(sorted(daten, key=lambda x: (zeit(x), x["id"])), key=lambda m: zeit(m).date()):
        if tag > jetzt.date() + timedelta(days=tage):
            break
        nachtrag = []
        ort_nachtrag = []
        for m in spiele:
            fertig = bool(m["h"]) and zeit(m) < jetzt
            if fertig:
                diff = int(m["h"]) - int(m["g"])
                ort_nachtrag.extend([((m["heim_id"], True), 3 if diff > 0 else int(diff == 0)),
                                     ((m["gast_id"], False), 3 if diff < 0 else int(diff == 0))])
                for heim in (True, False):
                    wert = None
                    if m["folge"] != "?":
                        info = ereignisse(m, heim)
                        wert = (info["erste"], m["folge"].startswith("G" if heim else "H"))
                    gegner = m["gast_id" if heim else "heim_id"]
                    nachtrag.append((m["heim_id" if heim else "gast_id"], wert,
                                     gegner, int(m["h" if heim else "g"])))
            fall = auswahl.get(m["id"])
            if not fall:
                continue
            heim = fall["ort"] == "Heim"
            team, favorit = (m["heim_id"], m["gast_id"]) if heim else (m["gast_id"], m["heim_id"])
            frueh, _ = vorher(vorherige[team], tag)
            _, hinten = vorher(vorherige[favorit], tag)
            schnitt, gegen = defensive(abwehr[favorit], tag)
            gruppe = 1 if fall["passt"] else 0 if fall["genug"] else -1
            eintrag = dict(id=m["id"], saison=m["saison"], tag=tag.isoformat(), heim=heim, gruppe=gruppe,
                           schnitt=schnitt, gegen=gegen, abstand=round(fall["q"]-fall["p"], 8),
                           team=fall["team"], favorit=fall["gegner"], frueh=frueh, hinten=hinten)
            eintrag["merkmale"] = dict(heim5=ortspunkte(ort[m["heim_id"], True], tag),
                                       gast5=ortspunkte(ort[m["gast_id"], False], tag),
                                       stark=len(fall["stark"]),
                                       gepunktet=sum(p > 0 for p in fall["stark"]),
                                       besser=gruppe)
            eintrag["heimfilter"] = heimfilter(heim, eintrag["abstand"])
            if fertig:
                eintrag.update(ereignisse(m, heim), ende=fall["ende"],
                               folge=m["folge"], minuten=m.get("minuten", "?"))
                rueckblick.append(eintrag)
            elif not m["h"] and zeit(m) > jetzt:
                eintrag.update(zeit=zeit(m).strftime("%H:%M"), form=[fall["p"], fall["q"]])
                vorschau.append(eintrag)
        for key, punkte in ort_nachtrag:
            ort[key].append((tag, punkte))
        for team, wert, gegner, tore in nachtrag:
            abwehr[gegner].append((tag, tore, wert[0] if wert else None))
            vorherige[team].append((tag, wert))
    return rueckblick, vorschau


def verdichten(ligen):
    """Teamnamen nur einmal in die statische Seite schreiben."""
    namen = {}
    felder = ["liga", "saison", "tag", "team", "favorit", "heim", "gruppe", "frueh", "hinten",
              "schnitt", "gegen", "abstand", "heimfilter", "halbzeit", "erste", "eroeffnet", "vorne", "zwei", "sieg", "ende", "folge", "minuten"]
    zeilen, vorschau, staende = [], [], {}
    for liga, (historie, kommende, stand) in ligen.items():
        staende[liga] = stand
        vorschau.extend(dict(x, liga=liga) for x in kommende)
        for x in historie:
            row = dict(x, liga=liga)
            for key in ("team", "favorit"):
                row[key] = namen.setdefault(row[key], len(namen))
            zeilen.append([row[k] for k in felder])
    return dict(felder=felder, namen=list(namen), spiele=zeilen, vorschau=vorschau, stand=staende,
                ligen={k: v[0] for k, v in basis.LIGEN.items()})


def ansicht(tage, jetzt=None):
    jetzt = jetzt or datetime.now(basis.BERLIN)
    ligen = {}
    for liga, (_, _, start) in basis.LIGEN.items():
        daten = basis.laden(liga)
        historie, kommende = analysieren(daten, jetzt, start, tage)
        stand = max((x["anstoss"][:10] for x in daten if x["h"]), default="")
        ligen[liga] = historie, kommende, stand
    daten = json.dumps(verdichten(ligen), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return VORLAGEN.read_text(encoding="utf-8").replace("TORVERLAUF_DATEN", daten)
