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
    for tor in folge:
        saldo += 1 if tor == seite else -1
        maximum = max(maximum, saldo)
    return dict(erste=erste, eroeffnet=folge.startswith(seite),
                vorne=maximum > 0, zwei=maximum >= 2, sieg=saldo > 0)


def vorher(reihe, tag):
    """Ausreichend vollständige Daten für einen Vorabvergleich, sonst keine Einstufung."""
    spiele = [x for t, x in reihe if 0 < (tag-t).days <= 365]
    minuten = [x[0] for x in spiele if x is not None and x[0] is not None]
    rueckstand = [x[1] for x in spiele if x is not None]

    def wert(werte, test):
        if len(werte) < basis.MIN_FORM or 5*len(werte) < 4*len(spiele):
            return None
        return [sum(test(v) for v in werte), len(werte)]

    return ([wert(minuten, lambda minute: 0 < minute <= grenze) for grenze in GRENZEN],
            wert(rueckstand, bool))


def analysieren(daten, jetzt, test_ab, tage):
    """Die Stärke kommt aus Phase 5. Vorabmerkmale nutzen nur frühere Kalendertage."""
    faelle, kommende = basis.untersuchen(daten, jetzt, test_ab)
    auswahl = {x["id"]: x for x in faelle + kommende}
    vorherige = defaultdict(lambda: deque(maxlen=basis.FORM))
    rueckblick, vorschau = [], []

    def zeit(m):
        return datetime.fromisoformat(m["anstoss"].replace("Z", "+00:00")).astimezone(basis.BERLIN)

    for tag, spiele in groupby(sorted(daten, key=lambda x: (zeit(x), x["id"])), key=lambda m: zeit(m).date()):
        if tag > jetzt.date() + timedelta(days=tage):
            break
        nachtrag = []
        for m in spiele:
            fertig = bool(m["h"]) and zeit(m) < jetzt
            if fertig:
                for heim in (True, False):
                    wert = None
                    if m["folge"] != "?":
                        info = ereignisse(m, heim)
                        wert = (info["erste"], m["folge"].startswith("G" if heim else "H"))
                    nachtrag.append((m["heim_id" if heim else "gast_id"], wert))
            fall = auswahl.get(m["id"])
            if not fall:
                continue
            heim = fall["ort"] == "Heim"
            team, favorit = (m["heim_id"], m["gast_id"]) if heim else (m["gast_id"], m["heim_id"])
            frueh, _ = vorher(vorherige[team], tag)
            _, hinten = vorher(vorherige[favorit], tag)
            gruppe = 1 if fall["passt"] else 0 if fall["genug"] else -1
            eintrag = dict(id=m["id"], saison=m["saison"], tag=tag.isoformat(), heim=heim, gruppe=gruppe,
                           team=fall["team"], favorit=fall["gegner"], frueh=frueh, hinten=hinten)
            if fertig:
                eintrag.update(ereignisse(m, heim), ende=fall["ende"],
                               folge=m["folge"], minuten=m.get("minuten", "?"))
                rueckblick.append(eintrag)
            elif not m["h"] and zeit(m) > jetzt:
                eintrag.update(zeit=zeit(m).strftime("%H:%M"), form=[fall["p"], fall["q"]])
                vorschau.append(eintrag)
        for team, wert in nachtrag:
            vorherige[team].append((tag, wert))
    return rueckblick, vorschau


def verdichten(ligen):
    """Teamnamen nur einmal in die statische Seite schreiben."""
    namen = {}
    felder = ["liga", "saison", "tag", "team", "favorit", "heim", "gruppe", "frueh", "hinten",
              "erste", "eroeffnet", "vorne", "zwei", "sieg", "ende", "folge", "minuten"]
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
