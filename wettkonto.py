"""Buchungen für die lokale Simulation vorbereiten. Keine Quoten nachladen."""
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

START = 1000
EINSATZ = 10
VORLAGE = Path(__file__).with_name("wettkonto.html")


def zeit(wert):
    try:
        dt = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, AttributeError, OverflowError):
        return None


def quote(wert):
    try:
        zahl = Decimal(str(wert))
        if zahl.is_finite() and 1 < zahl <= 100000:
            return format(zahl, "f")
    except InvalidOperation:
        pass
    return None


def buchung(spiele, preis, titel, gueltig=True):
    """Jeder Schein zählt einmal, auch wenn mehrere Partien enthalten sind."""
    starts = [zeit(s["anstoss"]) for s, _ in spiele]
    status = "abgerechnet"
    if any(s.get("ausgefallen") for s, _ in spiele):
        status = "entfallen"
    elif not gueltig or None in starts:
        status = "unklar"
    elif not quote(preis):
        status = "ohne Quote"
    elif any(s.get("ergebnis") is None for s, _ in spiele):
        status = "offen"
    sieg = status == "abgerechnet" and all(sum(s["ergebnis"]) >= grenze for s, grenze in spiele)
    return dict(name=titel, zeit=max(starts).isoformat() if None not in starts else "",
                status=status, quote=quote(preis), sieg=sieg)


def konten(h):
    gruppen = {}
    for feld, grenze, markt in (("quote", 2, "Über 1,5"), ("quote25", 3, "Über 2,5")):
        neu, alt = [], []
        for key, s in sorted(h.get("spiele", {}).items()):
            t = s.get("erste_tipps", {}).get(feld)
            if grenze == 3 and not t and not s.get("kandidat25"):
                continue
            titel = s["heim"] + " – " + s["gast"]
            if not t or t.get("altbestand"):
                alt.append(buchung([(s, grenze)], t.get("preis") if t else s.get(feld), titel))
                continue
            quelle = t.get("quelle") or {}
            start, stand, abruf = zeit(s["anstoss"]), zeit(t.get("zeit")), zeit(quelle.get("abruf"))
            ok = start and stand and stand < start and start == zeit(t.get("anstoss"))
            if quote(t.get("preis")):
                ok = (ok and abruf and abruf <= stand and quelle.get("linie") == grenze - .5
                      and quelle.get("anbieter") == "winamax.de" and t.get("fixtureId")
                      and t["fixtureId"] == quelle.get("fixtureId") == s.get("fixtureId"))
            neu.append(buchung([(s, grenze)], t.get("preis"), titel, ok))
        gruppen[markt + " · Ersttipps"] = neu
        if alt:
            gruppen[markt + " · Altbestand"] = alt

    for key, k in sorted(h.get("kombis", {}).items()):
        tipps = k["tipps"]
        spiele = [(h["spiele"][t["id"]], t["grenze"]) for t in tipps]
        stand = zeit(k.get("stand"))
        ok = stand and all(zeit(t.get("anstoss")) == zeit(s["anstoss"]) and zeit(s["anstoss"])
                           and stand < zeit(s["anstoss"]) for t, (s, _) in zip(tipps, spiele))
        titel = " · ".join(f'{s["heim"]} – {s["gast"]} (Ü {g-1},5)' for s, g in spiele)
        name = f'{len(tipps)}er-Kombi · {k["art"]}'
        gruppen.setdefault(name, []).append(buchung(spiele, k.get("quote"), titel, ok))
    for liste in gruppen.values():
        liste.sort(key=lambda x: x["zeit"])
    return gruppen


def ansicht(h):
    from vorsprung import vergleich, zukunft
    daten = dict(start=START, einsatz=EINSATZ, gruppen={**konten(h), **vergleich(), 'Heimfilter · Paralleltest': zukunft(h)})
    jsontext = json.dumps(daten, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return VORLAGE.read_text(encoding="utf-8").replace("KONTODATEN", jsontext)
