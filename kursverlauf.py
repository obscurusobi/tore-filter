"""Zusätzliche Vorabkurse. Keine Änderung der ursprünglichen Quoten oder Filter."""
from datetime import datetime, timedelta, timezone

PUFFER = 20
PRO_TAG = 4
FENSTER = timedelta(minutes=25)


def kandidaten(h, jetzt):
    for t in h.get("tipps", []):
        if not t.get("goldBasis") or t.get("markt") != "Über":
            continue
        start = datetime.fromisoformat(t["zeit"])
        if jetzt < start and datetime.fromisoformat(t["stand"]) < start:
            yield t["spiel"], start


def faellig(h, jetzt):
    return any(start-jetzt <= FENSTER and
               "vorab" not in h.get("kursverlauf", {}).get(sid, {})
               for sid, start in kandidaten(h, jetzt))


def speichern(h, nba, vorher, uhr=lambda: datetime.now(timezone.utc)):
    jetzt = uhr()
    if not h.get("einsatz", {}).get("geprueft"):
        return
    h.setdefault("kursAb", h["lauf"])
    geplant = []
    for sid, start in set(kandidaten(h, jetzt)):
        restzeit = start-jetzt
        art = "vorab" if restzeit <= FENSTER else "ausfall"
        if art == "ausfall":
            if restzeit > timedelta(minutes=90) or vorher.get(sid, {}) == h.get("gold", {}).get(sid, {}):
                continue
        if art not in h.get("kursverlauf", {}).get(sid, {}):
            geplant.append((start, sid, art))
    if not geplant:
        return
    monat = jetzt.strftime("%Y-%m")
    if monat != h.get("monat"):
        nba.api(h)  # kostenloser Eventkalender liefert den neuen Kontostand
        h["monat"] = monat
    spiele, tage = nba.monatsplan(h, jetzt, 0)
    reserve = spiele + tage + PUFFER + PRO_TAG*tage
    for start, sid, art in sorted(geplant):
        if uhr() >= start:
            continue
        extra = PRO_TAG if art == "ausfall" else 0
        if h["rest"] <= reserve + extra:
            print("Quotenvergleich pausiert, Monatsreserve erreicht")
            continue
        try:
            event = nba.api(h, "/"+sid+"/odds", bookmakers=nba.ANBIETER,
                            markets="player_points", oddsFormat="decimal")
            zeit = uhr()
            if event["id"] != sid or zeit >= min(start, datetime.fromisoformat(event["commence_time"])):
                continue
            preise = {}
            angebote, _, _ = nba.marktpreise(event, h["spieler"], ganze=True)
            for (pid, markt, linie), kurse in angebote.items():
                if markt != "DD":
                    preise.setdefault(pid, {}).setdefault(markt, []).append([linie, kurse])
            h.setdefault("kursverlauf", {}).setdefault(sid, {})[art] = dict(
                zeit=zeit.isoformat(), preise=preise)
        except Exception as exc:
            print("::warning::Quotenvergleich fehlgeschlagen", type(exc).__name__)
            break
