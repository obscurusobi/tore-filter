"""Unabhängige Filter für Mannschaftstore und torarme Spiele. Keine API-Aufrufe."""
from datetime import datetime, timezone


def profil(form):
    spiele = form["spiele"]
    n = len(spiele)
    return {
        "eigene": form["schnitt"],
        "gegner": sum(x["fremde"] for x in spiele) / n,
        "gesamt": sum(x["eigene"] + x["fremde"] for x in spiele) / n,
        "doppelt": sum(x["eigene"] >= 2 for x in spiele),
        "kassiert": sum(x["fremde"] >= 2 for x in spiele),
    }


def pruefen(a, b, teamregeln, unterregeln):
    """Prüft beide Spielrichtungen. Unter-Linien benötigen danach noch den H2H-Test."""
    if not a or not b:
        return {}, []
    heim, gast = profil(a), profil(b)
    teams = {}
    for seite, offensiv, defensiv in (("heim", heim, gast), ("gast", gast, heim)):
        for stufe, (tore, anzahl, gegen, haeufigkeit) in teamregeln.items():
            if (offensiv["eigene"] >= tore and offensiv["doppelt"] >= anzahl
                    and defensiv["gegner"] >= gegen and defensiv["kassiert"] >= haeufigkeit):
                teams[seite] = stufe
                break
    linien = []
    for grenze, (gesamt, eigene, fremde, mindestzahl, _) in unterregeln.items():
        if all(p["gesamt"] <= gesamt and p["eigene"] <= eigene and p["gegner"] <= fremde
               and sum(x["eigene"] + x["fremde"] < grenze for x in f["spiele"]) >= mindestzahl
               for p, f in ((heim, a), (gast, b))):
            linien.append(grenze)
    return teams, linien


def speichern(h, spiele):
    """Pro Spiel und Auswahl die erste passende Momentaufnahme vor Anpfiff behalten."""
    jetzt = datetime.now(timezone.utc)
    for s in spiele:
        if s["anstoss"] <= jetzt:
            continue
        alt = h.setdefault("filterspiele", {}).setdefault(str(s["id"]), {
            "heim": s["heim"], "gast": s["gast"], "liga": s["liga"],
            "anstoss": s["anstoss"].isoformat(), "ergebnis": None, "tipps": {}, "staende": {}})
        if alt["ergebnis"] is not None or datetime.fromisoformat(alt["anstoss"]) <= jetzt:
            continue
        alt["anstoss"] = s["anstoss"].isoformat()
        stand = jetzt.isoformat()
        for key, stufe in s["tipps"].items():
            if key in alt["tipps"]:
                continue
            alt["tipps"][key] = {"stand": stand, "stufe": stufe}
            alt["staende"][stand] = {k: s[k] for k in ("a", "b", "h2h", "ort")}


def getroffen(key, ergebnis):
    if key in ("heim", "gast"):
        return ergebnis[0 if key == "heim" else 1] >= 2
    return sum(ergebnis) < float(key)
