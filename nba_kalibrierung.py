"""Fünftes NBA-Modell. Ausschließlich archivierte Daten, keine Netzabrufe."""
from collections import defaultdict
from datetime import datetime, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

OST = ZoneInfo("America/New_York")


def tag(t):
    return datetime.fromisoformat(t["zeit"]).astimezone(OST).date()


def paar(t):
    return tag(t), tuple(sorted(t["teams"]))


def voll(t):
    m = t.get("modell") or {}
    return (len(t.get("serie", [])) == 20 and isinstance(t.get("statistisch"), bool)
            and m.get("vorher") and m.get("minutenwert") is not None
            and (t.get("matchup") or {}).get("wert") is not None
            and t.get("stand") and datetime.fromisoformat(t["stand"]) < datetime.fromisoformat(t["zeit"]))


def schluessel(t):
    return t["spiel"], t["zeit"], t["id"], t["linie"], t["stand"]


def marktdaten(liste):
    index = {(schluessel(t), t["markt"]): t for t in liste if t.get("stand")}
    for t in liste:
        if not voll(t):
            continue
        andere = {"Über": "Unter", "Unter": "Über"}.get(t["markt"])
        seite = index.get((schluessel(t), andere), {})
        gegen = seite.get("kurse", {}) if andere else t.get("nein", {})
        q = max(t["kurse"].values())
        for name, preis in t["kurse"].items():
            u = gegen.get(name)
            if (preis != q or not u or u <= 1 or q <= 1 or not isfinite(u+q)
                    or (andere and t.get("erfasst", {}).get(name) != seite.get("erfasst", {}).get(name))):
                continue
            markt = u/(q+u)
            m = t["modell"]
            # Halber Ausfalleffekt, Gegneranteil wie im Profil. Bei wenigen
            # Ausfallspielen wird der Effekt zusätzlich abgeschwächt.
            n = m.get("ohne", 0)
            minuten = m["minutenwert"]
            form = minuten + .5*n/(n+3)*(m["wert"]-minuten)
            gegner = t["matchup"]["wert"] - .6*m["wert"]
            roh = max(0, min(1, (.6*form + gegner)/100))
            yield t, markt, roh-markt, q
            break


def treffer(t):
    if t["markt"] == "DD":
        return t["wert"] == 1
    return t["wert"] > t["linie"] if t["markt"] == "Über" else t["wert"] < t["linie"]


def berechnen(archiv, tipps, jetzt=None):
    """Mit jetzt nur künftige Prognosen speichern, sonst Rückrechnung für die Anzeige."""
    tage = defaultdict(list)
    if not jetzt:
        for t in archiv + tipps:
            t.pop("nachgerechnet", None)
    belegt = {paar(t) for t in archiv if voll(t)}
    for t, markt, delta, q in marktdaten(archiv):
        tage[tag(t)].append((t, markt, delta, q, True))
    for t in tipps:
        if jetzt and datetime.fromisoformat(t["zeit"]) > jetzt:
            t.pop("kalibriert", None)
    for t, markt, delta, q in marktdaten(tipps):
        tage[tag(t)].append((t, markt, delta, q, False))

    # Regularisierte kleinste Quadrate für Treffer minus Markt.
    # Start bei halbem Modellgewicht. Ein voller Puffertag für späte Spiele.
    zaehler, nenner, anzahl = .5, 1., 0
    ausstehend = []
    for datum, zeilen in sorted(tage.items()):
        while ausstehend and ausstehend[0][0] < datum - timedelta(days=1):
            _, beispiele = ausstehend.pop(0)
            for x, y in beispiele:
                zaehler += x*y
                nenner += x*x
                anzahl += 1
        gewicht = max(0., min(.75, zaehler/nenner))
        auswahl = {}
        for t, markt, delta, q, historisch in zeilen:
            start = datetime.fromisoformat(t["zeit"])
            if not jetzt or (not historisch and jetzt < start and datetime.fromisoformat(t["stand"]) <= jetzt):
                p = round(round(100*(markt+gewicht*delta), 10), 1)
                abstand = round(p-100/q, 1)
                ziel = "kalibriert" if jetzt else "nachgerechnet"
                t[ziel] = dict(wert=p, markt=round(100*markt, 3), gewicht=round(100*gewicht, 2),
                               n=anzahl, abstand=abstand, auffaellig=sum(t["serie"][:10]) >= 7 and abstand >= 10,
                               stand=jetzt.isoformat() if jetzt else None)
            # Eine vorher festgelegte Profil-Auswahl pro Spieler und Spiel.
            # Ergebnisse erst nach der Auswahl berücksichtigen.
            if not historisch and paar(t) in belegt:
                continue
            if t["matchup"]["auffaellig"] and (not jetzt or start < jetzt):
                key = t["spiel"], t["id"]
                rang = (-round(t["matchup"]["wert"]-100/q, 1), t["markt"], str(t["linie"]))
                if key not in auswahl or rang < auswahl[key][0]:
                    auswahl[key] = rang, t, markt, delta
        ausstehend.append((datum, [(x, treffer(t)-m) for _, t, m, x in auswahl.values()
                                    if t.get("wert") is not None]))
