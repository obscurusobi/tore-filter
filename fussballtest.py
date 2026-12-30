"""Fußball-Einzelwetten und zeitlich getrennter Formtest ohne Netzwerk."""

from collections import defaultdict
from decimal import Decimal
from html import escape
from random import Random
import tore25
import backtest
import wettkonto

FELDER = ("quote", "quote25")


def zahl(x, stellen=1):
    return f"{x:.{stellen}f}".replace(".", ",")


def prozent(x):
    return zahl(x * 100) + " %"


def euro(cent):
    return zahl(cent / 100, 2) + " €"


def tabelle(kopf, zeilen):
    return (
        "<table><thead><tr>"
        + "".join(f"<th>{escape(str(k))}</th>" for k in kopf)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join(f"<td>{escape(str(x))}</td>" for x in z) + "</tr>"
            for z in zeilen
        )
        + "</tbody></table>"
    )


def archiv(h, zone, poisson):
    gruppen = defaultdict(list)
    for s in h.get("spiele", {}).values():
        start = wettkonto.zeit(s["anstoss"])
        if not start or s.get("ausgefallen"):
            continue
        for i, feld in enumerate(FELDER):
            t = s.get("erste_tipps", {}).get(feld)
            if i and not t and not s.get("kandidat25"):
                continue
            alt = not t or t.get("altbestand")
            t = t or {}
            zeit = wettkonto.zeit(t.get("zeit"))
            if not alt and not (
                zeit and zeit < start and wettkonto.zeit(t.get("anstoss")) == start
            ):
                continue
            q = wettkonto.quote(t.get("preis", s.get(feld)))
            if q and not alt:
                quelle = t.get("quelle") or {}
                abruf = wettkonto.zeit(quelle.get("abruf"))
                if not (
                    abruf
                    and abruf <= zeit
                    and quelle.get("linie") == 1.5 + i
                    and quelle.get("anbieter") == "winamax.de"
                    and t.get("fixtureId")
                    and t["fixtureId"] == quelle.get("fixtureId") == s.get("fixtureId")
                ):
                    q = None
            p = None
            if i:
                p = poisson(s["summe"], 2.5) if alt and s.get("summe") else t.get("p25")
            erg = s.get("ergebnis")
            gruppen[bool(alt)].append(
                dict(
                    markt=i,
                    gegentortest=t.get("gegentortest"),
                    tag=str(start.astimezone(zone).date()),
                    liga=s["liga"],
                    p=p,
                    v1=t.get("modell_v1"),
                    neu=t.get("p25_neu") if i else None,
                    q=float(q) if q else None,
                    hit=None if erg is None else int(sum(erg) >= 2 + i),
                )
            )

    return gruppen


def intervall(tage):
    if len(tage) < 20:
        return "ab 20 Tagen"
    zufall = Random(247)
    gruppen = list(tage.values())
    werte = []
    for _ in range(2000):
        stichprobe = zufall.choices(gruppen, k=len(gruppen))
        werte.append(sum(x[0] for x in stichprobe) / sum(x[1] for x in stichprobe))
    werte.sort()
    return prozent(werte[49]) + " – " + prozent(werte[1949])


def statistik(liste):
    fertig = [x for x in liste if x["hit"] is not None]
    bezahlt = [x for x in fertig if x["q"]]
    tage, ligen = defaultdict(lambda: [0, 0]), defaultdict(int)
    for x in bezahlt:
        netto = (round(Decimal(str(x["q"])) * 100) if x["hit"] else 0) - 100
        tage[x["tag"]][0] += netto
        tage[x["tag"]][1] += 100
        ligen[x["liga"]] += netto
    saldo = sum(ligen.values())
    n, k = len(fertig), sum(x["hit"] for x in fertig)
    return [
        len(liste) - n,
        f"{k} / {n}",
        prozent(k / n) if n else "–",
        n - len(bezahlt),
        euro(100 * len(bezahlt)),
        euro(saldo + 100 * len(bezahlt)) if bezahlt else "–",
        euro(saldo) if bezahlt else "–",
        prozent(saldo / 100 / len(bezahlt)) if bezahlt else "–",
        len(tage),
        intervall(tage),
        euro(saldo - max(v[0] for v in tage.values())) if len(tage) > 1 else "–",
        euro(saldo - max(ligen.values())) if len(ligen) > 1 else "–",
    ]


def gegentorbilanz(h, zone, poisson, grenze, markt=1):
    linie = ("Über 1,5", "Über 2,5")[markt]
    kennung = ("gegentortest15", "gegentortest")[markt]
    basis = [x for x in archiv(h, zone, poisson)[False] if x["markt"] == markt and x["gegentortest"]]
    test = [x for x in basis if x["gegentortest"]["passt"]]
    links, rechts = statistik(basis), statistik(test)
    labels = ["Offen", "Treffer / beendet", "Trefferquote", "Beendet ohne Quote",
              "Einsatz", "Auszahlung", "Saldo", "Rendite"]
    return (
        f'<details id="{kennung}" class="gegentortest"><summary><span class="teams">Gegentorfilter · {linie}'
        f'<small>Paralleltest · {len(test)} von {len(basis)} Ersttipps erfüllen die Zusatzregel</small>'
        '</span><b>Details</b></summary>'
        f'<p>Beide Teams haben in ihren letzten fünf Spielen ohne direkte Duelle jeweils '
        f'mindestens {zahl(grenze)} Gegentore pro Spiel im Schnitt kassiert.</p>'
        '<p>Ab Teststart zählen nur neue Ersttipps vor Anpfiff. Die Testspiele sind Teil der '
        'Grundauswahl. Endstände nach 90 Minuten zählen auch ohne Quote. Für die Simulation '
        'gilt 1 € je Spiel mit belegter Winamax-Erstquote, ohne Abzüge.</p>'
        '<style>.gegentortest table{width:100%;font-size:14px;border-collapse:collapse}'
        '.gegentortest :is(th,td){text-align:right;padding:7px 2px;border-bottom:1px solid var(--border)}'
        '.gegentortest :is(th,td):first-child{text-align:left}</style>'
        + tabelle([linie, "Alle", "Mit Filter"], zip(labels, links, rechts))
        + '</details>'
    )


def kalibrierung(liste):
    daten = [x for x in liste if x["p"] is not None and x["hit"] is not None]
    if not daten:
        return "<p>Noch keine abgeschlossenen Über-2,5-Prognosen.</p>"
    gruppen = defaultdict(list)
    for x in daten:
        gruppen[min(9, int(x["p"] * 10))].append(x)
    fehler = sum((x["p"] - x["hit"]) ** 2 for x in daten) / len(daten)
    return (
        "<h3>Über 2,5 · Schätzung und Ergebnis</h3>"
        + "<p>Ø Modell "
        + prozent(sum(x["p"] for x in daten) / len(daten))
        + " · Tatsächlich "
        + prozent(sum(x["hit"] for x in daten) / len(daten))
        + "</p>"
        + tabelle(
            ["Bereich", "Spiele", "Ø Modell", "Treffer"],
            [
                (
                    f"{i * 10}–{i * 10 + 10} %",
                    len(g),
                    prozent(sum(x["p"] for x in g) / len(g)),
                    prozent(sum(x["hit"] for x in g) / len(g)),
                )
                for i, g in sorted(gruppen.items())
            ],
        )
        + f"<p>Brier-Score {zahl(fehler, 4)} · Je näher an 0, desto genauer. "
        "Liegt der Modellwert über der Trefferquote, war die Schätzung in dieser Gruppe zu hoch.</p>"
    )


def bilanz(liste):
    if not liste:
        return "<p>Noch keine eindeutig datierten Ersttipps. Der Altbestand ist separat aufgeführt.</p>"
    spalten = [statistik([x for x in liste if x["markt"] == i]) for i in range(2)]
    labels = [
        "Offen",
        "Treffer",
        "Trefferquote",
        "Fertig ohne Quote",
        "Einsatz",
        "Auszahlung",
        "Nettogewinn",
        "Rendite",
        "Tage mit Quote",
        "95 % Renditebereich",
        "Ohne besten Tag",
        "Ohne beste Liga",
    ]
    html = tabelle(["Je 1 €", "Über 1,5", "Über 2,5"], zip(labels, *spalten))
    gruppen = defaultdict(list)
    for x in liste:
        if x["p"] is not None and x["q"] and x["hit"] is not None:
            diff = x["p"] - 1 / x["q"]
            gruppen[
                0 if diff < 0 else 1 if diff < 0.1 else 2 if diff < 0.2 else 3
            ].append(x)
    if gruppen:
        zeilen = []
        for i, g in sorted(gruppen.items()):
            v = statistik(g)
            zeilen.append(
                (["unter 0", "0 bis <10", "10 bis <20", "ab 20"][i], len(g), v[6], v[7])
            )
        html += "<h3>Über 2,5 · Abstand in Prozentpunkten</h3>" + tabelle(
            ["Abstand", "Wetten", "Netto", "Rendite"], zeilen
        )
    return html + kalibrierung(liste)


def filtervergleich(app):
    gruppen = backtest.berechnen(backtest.laden(), app.form, app.h2h, app.auswahl)
    zeilen = []
    for i, name in enumerate(backtest.ARTEN):
        k, n, alle, gesamt = [sum(g["werte"][i][j] for g in gruppen) for j in range(4)]
        if n and gesamt:
            delta = 100 * (k / n - alle / gesamt)
            zeilen.append(
                (
                    name,
                    prozent(k / n),
                    prozent(alle / gesamt),
                    ("+" if delta > 0 else "") + zahl(delta),
                )
            )
    return (
        "<h3>Was bringt die Auswahl?</h3><p>Vergleich mit allen auswertbaren Fällen desselben Markts, einschließlich der ausgewählten Tipps. Bei Teamtoren zählt jede Mannschaft einzeln. Differenz in Prozentpunkten. Ein höherer Trefferanteil allein belegt keinen Gewinn.</p>"
        + tabelle(["Markt", "Filter", "Alle", "Differenz"], zeilen)
    )


def historisch(app):
    saison = defaultdict(list)
    gruppen = defaultdict(list)
    for r, ha, hb, duelle in backtest.zeitreihe(backtest.laden(), "2023-24"):
        a, b = app.form(ha, r["heim"], r["gast"]), app.form(hb, r["gast"], r["heim"])
        if not a or not b:
            continue
        u, k, _ = app.auswahl(a, b, app.h2h(duelle))
        for i, aktiv in enumerate((u, k)):
            if aktiv:
                gruppen[r["liga"], i].append(
                    dict(
                        hit=int(int(r["tore_heim"]) + int(r["tore_gast"]) >= 2 + i),
                        p=app.p_ueber(a["schnitt"] + b["schnitt"], 2.5) if i else None,
                    )
                )
                saison[r["saison"], i].append(gruppen[r["liga"], i][-1])
    gesamt = [x for g in gruppen.values() for x in g]

    def wert(g):
        return (
            f"{sum(x['hit'] for x in g)}/{len(g)} · "
            + prozent(sum(x["hit"] for x in g) / len(g))
            if g
            else "–"
        )

    zeilen = [
        (name, wert(gruppen[key, 0]), wert(gruppen[key, 1]))
        for key, name in backtest.LIGEN.items()
    ]
    zeilen.append(
        (
            "Gesamt",
            wert([x for x in gesamt if x["p"] is None]),
            wert([x for x in gesamt if x["p"] is not None]),
        )
    )
    jahre = [
        (jahr, wert(saison[jahr, 0]), wert(saison[jahr, 1]))
        for jahr in sorted({s for s, _ in saison})
    ]
    return (
        tabelle(["Liga", "Über 1,5", "Über 2,5"], zeilen)
        + tabelle(["Saison", "Über 1,5", "Über 2,5"], jahre)
        + kalibrierung(gesamt)
        + filtervergleich(app)
    )


def modellvergleich(historie, live):
    def mittel(g, key):
        return sum(x[key] for x in g) / len(g)

    def score(g, key):
        return sum((x[key] - x["hit"]) ** 2 for x in g) / len(g)

    def werte(g):
        return tabelle(
            ["Ø Modell", "Alt", "Neu", "Ergebnis"],
            [
                (
                    "Über 2,5",
                    prozent(mittel(g, "p")),
                    prozent(mittel(g, "neu")),
                    prozent(mittel(g, "hit")),
                ),
                ("Brier ↓", zahl(score(g, "p"), 4), zahl(score(g, "neu"), 4), "–"),
            ],
        )

    paare = [x for x in live if x["p"] is not None and x["neu"] is not None]
    fertig = [x for x in paare if x["hit"] is not None]
    html = "<h3>Über 2,5 · Alt gegen Neu</h3><p>Alt nutzt die Poisson-Formel. Neu passt deren Niveau und Steigung an frühere Treffer an. Je kleiner der Brier-Score, desto geringer der mittlere Prognosefehler.</p>"
    html += f"<p>Vor Anpfiff gespeichert · {len(fertig)} ausgewertet, {len(paare) - len(fertig)} offen.</p>"
    if fertig:
        html += werte(fertig)
        zeilen = []
        for key, label in (("p", "Alt"), ("neu", "Neu")):
            auswahl = [x for x in fertig if x["q"] and x[key] * x["q"] > 1]
            v = statistik(auswahl)
            zeilen.append((label, len(auswahl), v[6], v[7]))
        html += (
            "<p>Zusatztest mit 1 € je Tipp, wenn die Prognose über 1 geteilt durch die Erstquote liegt.</p>"
            + tabelle(["Modell", "Tipps", "Netto", "Rendite"], zeilen)
        )
    if not historie:
        return html
    html += f"<h3>Rücktest · {len(historie)} identische Kandidaten</h3>" + werte(
        historie
    )
    zeilen = []
    for jahr in sorted({x["saison"] for x in historie}):
        g = [x for x in historie if x["saison"] == jahr]
        zeilen.append((jahr, len(g), zahl(score(g, "p"), 4), zahl(score(g, "neu"), 4)))
    html += tabelle(["Saison", "Tipps", "Brier alt", "Brier neu"], zeilen)
    html += "<p>Training ab 2022/23 jeweils nur mit früheren Spielzeiten aus fünf Ligen. Die Steigung wird auf 0 bis 1 begrenzt. Bei 0 zählt der bisherige Trefferanteil der Kandidaten. Der Test ist rückwirkend und keine Gewinnprognose. Für weitere Ligen ist die Übertragbarkeit ungeprüft.</p>"
    html += f"<p>Zum Vergleich · Nur der frühere Durchschnitt erreicht einen Brier-Score von {zahl(score(historie, 'basis'), 4)}.</p>"
    return html


def ansicht(h, app):
    g = archiv(h, app.BERLIN, app.p_ueber)
    _, historie = tore25.archiv(app.form, app.h2h, app.auswahl, app.p_ueber)
    return (
        """<!-- fussballtest --><style>
#fussballtest{margin:18px 0;padding:0 12px 10px;border:1px solid var(--border);border-radius:10px}
#fussballtest summary{color:var(--tone);font-weight:bold}
#fussballtest table{width:100%;border-collapse:collapse;font-size:clamp(11px,1.3vw,14px);table-layout:fixed}
#fussballtest td,#fussballtest th{border-bottom:1px solid var(--border);padding:8px 2px;text-align:right;overflow-wrap:anywhere}
#fussballtest td:first-child,#fussballtest th:first-child{text-align:left}
#fussballtest p{font-size:13px;color:var(--muted-foreground)}
</style><details id="fussballtest"><summary>Statistische Validierung · Fußball</summary>
<p>Eine Einzelwette pro Partie und Markt, nach 90 Minuten. Beide Märkte überschneiden sich und werden getrennt ausgewertet. Für die Trefferquote zählen alle Endstände. Für die Simulation zählt nur ein verfügbarer Preis je abgerechnetem Tipp.</p>
"""
        + modellvergleich(historie, g[False])
        + """<h3>Vor Anpfiff gespeicherte Ersttipps</h3>"""
        + bilanz(g[False])
        + """
<details><summary>Altbestand · eingeschränkte Aussagekraft</summary>
<p>Zeitpunkt und Herkunft der Quoten sind nicht vollständig belegt. Poisson-Werte wurden aus dem gespeicherten Torschnitt rekonstruiert.</p>"""
        + bilanz(g[True])
        + """</details>
<details><summary>Rücktest · 2023/24 bis 2025/26</summary>
<p>Nur frühere Spieltage derselben Liga zählen für die Form. Die heutigen Regeln wurden rückwirkend angewendet. Ohne historische Quoten ist keine Rendite bestimmbar.</p>"""
        + historisch(app)
        + """</details>
<details><summary>Was bedeuten die Werte?</summary><p>Die letzten beiden Zeilen zeigen den Nettogewinn ohne den erfolgreichsten Kalendertag bzw. die erfolgreichste Liga. Ab 20 abgerechneten Tagen werden ganze Tage 2.000-mal mit Zurücklegen gezogen. Angezeigt sind die mittleren 95 % der simulierten Renditen. Ein Strich steht für fehlende Daten.</p>
<p>Abstand = Poisson-Schätzung minus 1 geteilt durch die Quote. Das Testmodell für Über 1,5 steht getrennt in der Quotenanalyse. Die Simulation zählt 1 € Einsatz je Wette, ohne Steuern und Gebühren. Sie ist vom virtuellen Wettkonto getrennt.</p></details></details><!-- /fussballtest -->"""
    )
