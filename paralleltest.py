"""Vorab festgelegte Regeln aus Phase 3.1 auf denselben künftigen Spielen vergleichen."""
from datetime import datetime, timezone
from html import escape

import backtest
import filterlogik
import optimierung

# Index im Versuchsplan, unverändert für die gesamte Serie. Über 1,5 blieb gleich.
WAHL = {1: 6, 2: 3, 3: 7, 4: 4, 5: 5, 6: 5}
UNTER = {linie: optimierung.REGELN[i][WAHL[i]] for i, linie in enumerate((3.5, 2.5, 1.5), 4)}


def vorpruefung(a, b):
    if not a or not b:
        return False, False
    _, linien = filterlogik.pruefen(a, b, {}, UNTER)
    team = any(optimierung.entscheide(a, b, None, i, optimierung.REGELN[i][WAHL[i]]) for i in (2, 3))
    return team, bool(linien)


def erfassen(archiv, spiel):
    """Erste Auswahl je Filter auf beiden Seiten gleichzeitig festhalten."""
    jetzt = datetime.now(timezone.utc)
    if spiel["anstoss"] <= jetzt:
        return
    key = str(spiel["id"])
    alt = archiv.get(key)
    if alt and (alt.get("ergebnis") is not None or datetime.fromisoformat(alt["anstoss"]) <= jetzt):
        return
    for i, variante in WAHL.items():
        art = str(i)
        if alt and art in alt["vergleich"]:
            continue
        paare = [optimierung.entscheide(spiel["a"], spiel["b"], spiel["h2h"], i,
                                        optimierung.REGELN[i][j]) for j in (0, variante)]
        if not any(paare):
            continue
        if not alt:
            alt = archiv[key] = {"heim": spiel["heim"], "gast": spiel["gast"], "liga": spiel["liga"],
                                  "anstoss": spiel["anstoss"].isoformat(), "vergleich": {}, "ergebnis": None}
        alt["vergleich"][art] = {"original": paare[0], "variante": paare[1], "stand": jetzt.isoformat()}


def bilanz(h, i, seite):
    k = n = offen = 0
    for s in h.get("paralleltest", {}).values():
        if s.get("ausgefallen"):
            continue
        for tipp in s["vergleich"].get(str(i), {}).get(seite, []):
            tore = s["ergebnis"]
            if tore is None:
                offen += 1
                continue
            n += 1
            if i == 1:
                k += sum(tore) >= 3
            elif i in (2, 3):
                k += filterlogik.getroffen(tipp, tore)
            else:
                k += sum(tore) < (3.5, 2.5, 1.5)[i - 4]
    return k, n, offen


def ansicht(h):
    teile = ['<details id="paralleltest"><summary><span class="teams">Paralleltest'
             '<small>Original und Variante · echte Vorabtipps</small></span><b>Details</b></summary>',
             '<p>Beide Regeln werden erstmals gleichzeitig festgehalten, sobald eine davon passt. '
             'Gewertet wird nach 90 Minuten. Offene und ausgefallene Spiele zählen nicht zur Trefferquote. '
             'Über 1,5 blieb unverändert. Die Testvarianten beeinflussen weder die Einzeltipps noch die Kombis.</p>']
    if not h.get("paralleltest"):
        teile.append('<p class="hit">Start mit der nächsten automatischen Spielsuche. Keine rückwirkenden Tipps.</p>')
    for i, j in WAHL.items():
        teile.append(f'<h3>{escape(backtest.ARTEN[i])}</h3>')
        for seite, name in (("original", "Original"), ("variante", "Variante")):
            k, n, offen = bilanz(h, i, seite)
            teile.append(f'<div class="name"><span>{name} · {offen} offen</span>'
                         f'<b>{optimierung.quote((k, n)) if n else "–"}</b></div>')
        teile.append(f'<p class="leise">Variante · {optimierung.beschreibung(i, optimierung.REGELN[i][j])}</p>')
    return "".join(teile) + "</details>"
