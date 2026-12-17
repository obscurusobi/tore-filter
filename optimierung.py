"""Feste Versuchsreihe für Phase 3.1. Die Parameter der Live-Suche bleiben unangetastet."""
import csv
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import backtest
import filterlogik

TRAINING = ("2023-24", "2024-25")
PRUEFUNG = ("2025-26", "2026-27")
# Über: Mindestwerte für Summe, H2H-Schnitt, Anzahl Duelle, Spiele mit eigenem Tor.
# Team und Unter: Reihenfolge wie in TEAMREGELN und UNTERREGELN in app.py.
# Erste Zeile je Gruppe ist die ursprüngliche Regel. Bei Gleichstand hat sie Vorrang.
REGELN = (
    ((2, 2, 1, 4), (2.6, 2, 1, 4), (3, 2, 1, 4), (3.4, 2, 1, 4),
     (2, 2.5, 1, 4), (2, 2, 2, 4), (2, 2, 1, 5), (3, 2.5, 2, 4)),
    ((3.5, 3, 1, 4), (3.2, 3, 1, 4), (3.8, 3, 1, 4), (4, 3, 1, 4),
     (3.5, 2.5, 1, 4), (3.5, 3.5, 1, 4), (3.5, 3, 2, 4), (3.5, 3, 1, 5)),
    ((2, 4, 1.4, 3), (1.8, 4, 1.4, 3), (2.2, 4, 1.4, 3), (2.4, 4, 1.4, 3),
     (2, 4, 1.6, 3), (2, 4, 1.8, 3), (2, 4, 1.4, 4), (2.2, 4, 1.6, 3)),
    ((2.5, 5, 1.8, 4), (2.4, 5, 1.8, 4), (2.5, 5, 1.8, 3), (2.5, 4, 1.8, 4),
     (2.5, 5, 1.6, 3), (2.4, 5, 1.6, 3), (2.4, 4, 1.8, 4), (2.6, 4, 1.8, 3)),
    ((2.8, 1.5, 1.5, 4, 3), (2.6, 1.5, 1.5, 4, 3), (3, 1.6, 1.6, 4, 3),
     (2.8, 1.5, 1.5, 4, 2.5), (2.8, 1.5, 1.5, 4, 3.5), (2.8, 1.5, 1.5, 3, 3)),
    ((2.2, 1.2, 1.2, 4, 2.5), (2.2, 1.2, 1.2, 3, 2.5), (2.4, 1.4, 1.4, 4, 2.5),
     (2.4, 1.4, 1.4, 3, 2.5), (2.6, 1.4, 1.4, 3, 3), (2.6, 1.6, 1.6, 3, 2.5)),
    ((1.6, .8, .8, 4, 2), (1.8, 1, 1, 3, 2), (2, 1.2, 1.2, 3, 2.5),
     (2.2, 1.2, 1.2, 2, 2.5), (2.4, 1.4, 1.4, 2, 2.5), (2.4, 1.4, 1.4, 2, 3)),
)


def entscheide(a, b, d, i, regel):
    """Liefert die vor dem Spiel ausgewählten Seiten oder den Gesamtmarkt."""
    if i < 2:
        summe, schnitt, duelle, konstanz = regel
        if (d and d["anzahl"] >= duelle and d["schnitt"] >= schnitt
                and all(f["schnitt"] >= 1 and f["mit_tor"] >= konstanz for f in (a, b))
                and a["schnitt"] + b["schnitt"] >= summe):
            return ["gesamt"]
        return []
    if i < 4:
        # Standard schließt weiterhin alle ursprünglichen strengen Tipps aus.
        stufen = {"Streng": REGELN[3][0], "Standard": regel} if i == 2 else {"Streng": regel}
        teams, _ = filterlogik.pruefen(a, b, stufen, {})
        return [s for s, stufe in teams.items() if stufe == ("Standard" if i == 2 else "Streng")]
    grenze = (3.5, 2.5, 1.5)[i - 4]
    if not d or d["schnitt"] > regel[-1]:
        return []
    _, linien = filterlogik.pruefen(a, b, {}, {grenze: regel})
    return ["gesamt"] if linien else []


def messen(daten, form, h2h, jahre, varianten):
    bilanz = defaultdict(lambda: [0, 0])
    for r, ha, hb, hd in backtest.zeitreihe(daten, min(jahre)):
        jahr = r["saison"]
        if jahr not in jahre:
            continue
        a, b = form(ha, r["heim"], r["gast"]), form(hb, r["gast"], r["heim"])
        if not a or not b:
            continue
        d = h2h(hd)
        tore = [int(r["tore_heim"]), int(r["tore_gast"])]
        for i, ids in enumerate(varianten):
            for j in ids:
                for seite in entscheide(a, b, d, i, REGELN[i][j]):
                    if i < 2:
                        ok = sum(tore) >= 2 + i
                    elif i < 4:
                        ok = filterlogik.getroffen(seite, tore)
                    else:
                        ok = sum(tore) < (3.5, 2.5, 1.5)[i - 4]
                    wert = bilanz[i, j, jahr]
                    wert[0] += int(ok)
                    wert[1] += 1
    return bilanz


def waehlen(bilanz, i, wilson):
    """Maximiere die schlechtere der beiden Wilson-Untergrenzen (95 %)."""
    scores = {}
    for j in range(len(REGELN[i])):
        werte = [bilanz[i, j, jahr] for jahr in TRAINING]
        if all(n >= 30 and 2*n >= bilanz[i, 0, jahr][1] for (_, n), jahr in zip(werte, TRAINING)):
            scores[j] = min(wilson(k, n) for k, n in werte)
    return max(scores, key=scores.get, default=None)


def lernen(daten, form, h2h, wilson):
    vorlauf = [r for r in daten if r["saison"] <= TRAINING[-1]]
    training = messen(vorlauf, form, h2h, TRAINING, [range(len(g)) for g in REGELN])
    return training, [waehlen(training, i, wilson) for i in range(len(REGELN))]


def pruefen(daten, form, h2h, wahl):
    varianten = [[0, j] if j else [0] for j in wahl]
    return messen(daten, form, h2h, PRUEFUNG, varianten)


def kontrolldaten():
    # OpenFootball, Stand 254520874b77d916d77ce64888e7889963b4efc6, bis 20.09.2026.
    # Wie im Hauptarchiv nur Endstände, ES Troyes AC unter dem bisherigen Namen ESTAC Troyes.
    with Path(__file__).with_name("data").joinpath("kontrolltest.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def beschreibung(i, regel):
    werte = [str(x).replace(".", ",") for x in regel]
    if i < 2:
        return "Ø-Summe ≥ {}, Duell-Ø ≥ {}, mindestens {} Duell(e), in ≥ {}/5 selbst getroffen".format(*werte)
    if i < 4:
        return ("Ø eigene Tore ≥ {}, mindestens zweimal getroffen in ≥ {}/5, Gegner mit Ø ≥ {} "
                "Gegentoren und mindestens zwei Gegentoren in ≥ {}/5").format(*werte)
    return ("Ø gesamt ≤ {}, eigene Tore ≤ {}, Gegentore ≤ {}, mindestens {}/5 unter der Linie, "
            "Duell-Ø ≤ {}").format(*werte)


def quote(wert):
    k, n = wert
    return (f"{100*k/n:.1f} %".replace(".", ",") + f" ({k}/{n})") if n else "Keine Tipps"


@lru_cache(maxsize=1)
def bericht(form, h2h, wilson):
    daten = backtest.laden()
    training, wahl = lernen(daten, form, h2h, wilson)
    test = pruefen(daten + kontrolldaten(), form, h2h, wahl)
    html = ["""<details id="regeltest"><summary><span class="teams">Filtervergleich
    <small>Ursprüngliche Regel und Testvariante · 7 Filter</small></span><b>Details</b></summary>
    <p>Die Auswahl erfolgte ausschließlich mit 2023/24 und 2024/25.
    Die erste Zeile je Filter zeigt den späteren Vergleich 2025/26. Dessen Gesamtergebnisse waren bereits bekannt.
    Der zusätzliche Kontrolltest enthält 250 zuvor ungenutzte Ligaspiele bis 20.09.2026.</p>
    <p class="leise">Prozent und Treffer/Tipps. Öffne eine Zeile für die Grenzwerte und alle vier Zeiträume.
    Wenige Tipps können starke Ausschläge verursachen. Die Live-Regeln bleiben unverändert.</p>"""]
    for i, j in enumerate(wahl):
        alt = test[i, 0, PRUEFUNG[0]]
        neu = test[i, j, PRUEFUNG[0]]
        vergleich = (f"{quote(alt)} → {quote(neu)}" if j else
                     (f"{quote(alt)} · Original gewählt" if j == 0 else "Zu wenige Trainingsdaten"))
        html.append(f'<details><summary><span class="teams">{backtest.ARTEN[i]}'
                    f'<small>{vergleich}</small></span><b></b></summary>'
                    f'<p>Original · {beschreibung(i, REGELN[i][0])}</p>')
        if j:
            html.append(f'<p class="hit">Variante · {beschreibung(i, REGELN[i][j])}</p>')
        for jahr, art in zip(TRAINING + PRUEFUNG, ("Training", "Training", "Vergleich", "Kontrolle bis 20.09.")):
            werte = training if jahr in TRAINING else test
            html.append(f'<p><b>{jahr.replace("-", "/")} · {art}</b><br>Original · {quote(werte[i, 0, jahr])}')
            if j:
                html.append(f'<br>Variante · {quote(werte[i, j, jahr])}')
            html.append('</p>')
        html.append('</details>')
    html.append(f"""<p class="leise">Methode · {sum(map(len, REGELN))} Regeln einschließlich der Originale.
    Je Trainingssaison mindestens 30 Tipps und mindestens halb so viele wie beim Original.
    Für jede Regel wird die vorsichtige Untergrenze der Trefferquote berechnet (Wilson, 95 %).
    Entscheidend ist der niedrigere Wert der beiden Trainingsjahre. Das ist eine Auswahlhilfe,
    kein Nachweis einer Verbesserung. Die Teamstufen wurden einzeln getestet und können sich in
    den Varianten überschneiden. Standard schließt die ursprünglich strengen Tipps aus.</p>
    <p class="leise">Nur Ligaspiele, keine Quoten oder Gewinne.
    <a class="hit" href="https://github.com/openfootball/football.json/tree/254520874b77d916d77ce64888e7889963b4efc6">OpenFootball</a>
    · Fester Datenstand, kein laufender Saisonvergleich.</p></details>""")
    return "".join(html)
