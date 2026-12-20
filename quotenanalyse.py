"""Quotenanalyse ohne Netzabrufe. Die Spielauswahl bleibt unabhängig vom Modell."""
from collections import defaultdict
from functools import lru_cache
from statistics import mean

import backtest
import fussballtest
import kombis
import tore25


def zahl(x, stellen=2):
    return f"{x:.{stellen}f}".replace(".", ",")


def proz(x):
    return zahl(100*x) + " %"


def modell(a, b, heim, gast, beendet, tore, poisson):
    """Je Team bis zu 20 Spiele ohne direkte Duelle, Heim-/Auswärtsform doppelt."""
    reihen = []
    for liste, gegner, seite in ((a, gast, "homeTeam"), (b, heim, "awayTeam")):
        spiele = [m for m in beendet(liste)
                  if gegner not in (m["homeTeam"]["id"], m["awayTeam"]["id"])][:20]
        if len(spiele) < 5:
            return {}
        reihen.append([sum(tore(m)) for m in spiele for _ in range(1 + (m[seite]["id"] in (heim, gast)))])
    # Mittel der beiden Gesamt-Torschnitte berücksichtigt auch Gegentore.
    lam = mean(map(mean, reihen))
    return {feld: (poisson(lam, 1.5+i) + mean(
        mean(t >= 2+i for t in reihe) for reihe in reihen)) / 2
        for i, feld in enumerate(fussballtest.FELDER)}


def karte(s):
    html = '<div class="k25"><b>Quotenanalyse · Testmodell</b>'
    for i, feld in enumerate(fussballtest.FELDER):
        if i and not s["kandidat25"]:
            continue
        q = s.get(feld)
        u = s.get(feld+"_unter")
        p = s.get("modell", {}).get(feld)
        html += f'<p><b>Über {i+1},5</b> · ' + (f'Benötigt {proz(1/q)}' if q else 'Quote fehlt')
        if p:
            html += f'<br>Modell {proz(p)} · Faire Quote {zahl(1/p)}'
            if q:
                html += f'<br>Abstand {zahl(100*(p-1/q))} Prozentpunkte<br>Geschätzter Erwartungswert {proz(p*q-1)}'
        if q and s.get(feld+"_erstpreis"):
            html += f'<br>Erste Quote {zahl(s[feld+"_erstpreis"])} → letzter Abruf {zahl(q)} · keine Schlussquote'
        if q and u:
            marge = 1/q + 1/u
            html += f'<br>Unter-Quote {zahl(u)} · Aufschlag {proz(marge-1)}<br>Marktschätzung ohne Marge {proz(1/q/marge)}'
        html += '</p>'
    return html + '<small>Experimentelle Schätzung. Die Auswahl bleibt unverändert.</small></div>'


@lru_cache(maxsize=1)
def ruecktest(form, h2h, auswahl, beendet, tore, poisson):
    daten = defaultdict(list)
    for r, a, b, d in backtest.zeitreihe(backtest.laden(), "2023-24"):
        x, y = r["heim"], r["gast"]
        fa, fb = form(a, x, y), form(b, y, x)
        if not fa or not fb:
            continue
        ueber, kandidat, _ = auswahl(fa, fb, h2h(d))
        if not ueber:
            continue
        p = modell(a, b, x, y, beendet, tore, poisson)
        for i, feld in enumerate(fussballtest.FELDER):
            if not i or kandidat:
                hit = int(r["tore_heim"])+int(r["tore_gast"]) >= 2+i
                daten[i, r["saison"]].append((p[feld], hit))
    return daten


def vergleich(name, werte):
    return [name, len(werte), proz(mean(p for p, _ in werte)), proz(mean(h for _, h in werte)),
            zahl(mean((p-h)**2 for p, h in werte), 4)]


def bilanz(gruppen):
    zeilen = []
    for name, werte in gruppen.items():
        n = len(werte)
        netto = sum(q*h-1 for q, h in werte)
        zeilen.append([name, n, proz(mean(h for q,h in werte)), zahl(netto), proz(netto/n)])
    return fussballtest.tabelle(["Gruppe", "Anzahl", "Treffer", "Netto €", "Rendite"], zeilen) if zeilen else '<p>Noch keine abgerechneten Quoten.</p>'


def ansicht(h, zone, form, h2h, auswahl, beendet, tore, poisson):
    archiv = fussballtest.archiv(h, zone, poisson)
    test = ruecktest(form, h2h, auswahl, beendet, tore, poisson)
    html = """<style>
    #quotenanalyse{margin:18px 0;padding:12px;border:1px solid var(--border);border-radius:14px}
    #quotenanalyse table{width:100%;font-size:clamp(11px,2.7vw,14px);table-layout:fixed;border-collapse:collapse}
    #quotenanalyse td,#quotenanalyse th{padding:7px 2px;text-align:right;overflow-wrap:anywhere;border-bottom:1px solid var(--border)}
    #quotenanalyse tr>:first-child{text-align:left;width:26%}
    #quotenanalyse p{font-size:13px;line-height:1.55}
    </style><details id="quotenanalyse"><summary>Quotenanalyse · Fußball</summary>
    <p>Simulation mit 1 € je Tipp ohne Steuern und Gebühren. Nur abgerechnete Tipps mit Quote zählen für die Rendite. Beide Torgrenzen getrennt betrachten.</p>
    <p>Testmodell V1 kombiniert die beobachtete Trefferquote und eine Poisson-Schätzung zu gleichen Teilen. Pro Team zählen bis zu 20 Spiele mit eigenen und kassierten Toren, ohne direkte Duelle. Heimspiele des Heimteams und Auswärtsspiele des Gastes zählen doppelt.</p>
    <p>Benötigt = 100 geteilt durch die Quote. Die faire Quote ist der Kehrwert der Modellwahrscheinlichkeit. Erwartungswert = Wahrscheinlichkeit × Quote − 1. Bei passender Unter-Quote wird die Marge proportional herausgerechnet.</p>"""
    for i in range(2):
        html += f'<h3>Über {i+1},5</h3>'
        for alt, titel in ((False, "Ersttipps vor Anpfiff"), (True, "Altbestand · Quotenzeitpunkt unsicher")):
            daten = [t for t in archiv[alt] if t["markt"] == i and t["hit"] is not None]
            if alt and not daten:
                continue
            grenzen = [1,1.10,1.20,1.30,1.40] if not i else [1,1.40,1.60,1.80,2]
            gruppen, ligen = defaultdict(list), defaultdict(list)
            for t in sorted(daten, key=lambda t: t["q"] or 0):
                q = t["q"]
                if q:
                    j = max(j for j,g in enumerate(grenzen) if g <= q)
                    name = (zahl(grenzen[j])+"–<"+zahl(grenzen[j+1]) if j+1<len(grenzen) else "ab "+zahl(grenzen[j]))
                    gruppen[name].append((q,t["hit"]))
                    ligen[t["liga"]].append((q,t["hit"]))
            html += f'<h4>{titel}</h4>' + bilanz(gruppen)
            if ligen:
                html += '<details><summary>Nach Liga</summary>'+bilanz(ligen)+'</details>'
            html += f'<p>Ohne Quote ausgeschlossen · {sum(not t["q"] for t in daten)}</p>'
        zeilen = [vergleich(saison, werte) for (markt,saison),werte in sorted(test.items()) if markt==i]
        live = [(t["v1"], t["hit"]) for t in archiv[False] if t["markt"]==i and t["v1"] is not None and t["hit"] is not None]
        gesamt = [paar for (markt, _), werte in sorted(test.items()) if markt == i for paar in werte]
        if gesamt:
            zeilen.append(vergleich("V1 gesamt", gesamt))
        if i and gesamt:
            _, bisher = tore25.archiv(form, h2h, auswahl, poisson)
            ref = [(t["neu"], t["hit"]) for t in bisher if t["saison"] >= "2023-24"]
            if len(ref) == len(gesamt):
                zeilen.append(vergleich("Bisher gesamt", ref))
        if live:
            zeilen.append(vergleich("Ersttipps", live))
            if i:
                paar = [t for t in archiv[False] if t["markt"]==i and t["v1"] is not None and t["neu"] is not None and t["hit"] is not None]
                for feld, titel in (("v1","V1 direkt"),("neu","Kalibriert")):
                    if paar:
                        zeilen.append(vergleich(titel, [(t[feld],t["hit"]) for t in paar]))
        html += '<h4>Modellprüfung · auch ohne Quote</h4>'+fussballtest.tabelle(["Zeitraum","Spiele","Modell","Treffer","Brier"], zeilen)
        if gesamt:
            baender = defaultdict(list)
            for p, hit in gesamt:
                baender[min(9, int(p*10))].append((p, hit))
            reihen = [vergleich(f"{j*10}–{j*10+10} %", werte) for j, werte in sorted(baender.items())]
            html += '<details><summary>Rücktest nach Prognosehöhe</summary>' + fussballtest.tabelle(
                ["V1", "Spiele", "Modell", "Treffer", "Brier"], reihen) + '</details>'
        if not live:
            html += '<p>Noch keine abgerechneten Ersttipps mit Testmodell.</p>'
    html += """<p>Der Brier-Wert misst den mittleren quadratischen Prognosefehler. Kleiner ist besser. Bisher gesamt zeigt das bisherige kalibrierte Modell für Über 2,5. Der direkte Vergleich nutzt identische Spiele. Im Rücktest zählen nur frühere Spieltage derselben Liga. Live können weitere Wettbewerbe einfließen. Kleine Gruppen sind wenig aussagekräftig.</p><h3>Kombis nach Größe und Markt</h3>"""
    gruppen = defaultdict(list)
    for k in h.get("kombis",{}).values():
        status = kombis.status(h,k)
        if status in ("Getroffen","Verfehlt") and kombis.passt(k, zone):
            gruppen[f'{len(k["tipps"])}er · {k["art"]}'].append((float(k["quote"]),status=="Getroffen"))
    return html + bilanz(dict(sorted(gruppen.items()))) + '<p>Kombis können dieselben Spiele enthalten. Ihre Ergebnisse sind voneinander abhängig.</p></details>'
