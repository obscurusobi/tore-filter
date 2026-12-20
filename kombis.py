"""Statistische Tageskombinationen. Keine Buchmacheranfragen."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP
from html import escape as e
from itertools import combinations
from math import isfinite, prod

import quotentest

BERLIN = ZoneInfo("Europe/Berlin")
ZIELQUOTE = Decimal("2.00")
MAX_ABSTAND = timedelta(hours=3)
ARTEN = ("Über 1,5", "Über 2,5", "Gemischt")


def staerke(s):
    """Sortierwert, keine Wahrscheinlichkeit. Alle vier Merkmale auf 0 bis 1 begrenzen."""
    formen = (s["a"], s["b"])
    gegentore = sum(sum(x["fremde"] for x in f["spiele"]) / len(f["spiele"]) for f in formen)
    konstanz = sum(f["mit_tor"] / len(f["spiele"]) for f in formen) / 2
    return (40 * min(1, s["summe"]/5) + 25 * min(1, s["h2h"]["schnitt"]/5)
            + 20 * min(1, gegentore/5) + 15 * konstanz)


def preis(tipps):
    gesamt = Decimal(1)
    for t in tipps:
        gesamt *= Decimal(str(t["quote"]))
    return str(gesamt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def abweichung(quote):
    return abs(Decimal(quote) - ZIELQUOTE)


def bilden(h, treffer, stand=None):
    """Je Spieltag, Typ und Länge Zielquote, enge Anstoßzeiten und Statistik berücksichtigen."""
    jetzt = datetime.now(timezone.utc)
    tage = defaultdict(lambda: {2: [], 3: []})
    for s in treffer:
        key = str(s["id"])
        alt = h["spiele"].get(key)
        if (not alt or alt.get("ergebnis") is not None or alt.get("ausgefallen")
                or s["anstoss"] <= jetzt or datetime.fromisoformat(alt["anstoss"]) <= jetzt):
            continue
        optionen = tage[s["anstoss"].astimezone(BERLIN).date()]
        for grenze, feld in ((2, "quote"), (3, "quote25")):
            q = s.get(feld)
            if grenze == 3 and not s["kandidat25"]:
                continue
            if type(q) not in (int, float) or not isfinite(q) or q <= 1:
                continue
            optionen[grenze].append({"id": key, "grenze": grenze, "quote": q,
                "modell_v1": s.get("modell", {}).get(feld),
                "wert": round(staerke(s), 2), "summe": round(s["summe"], 2),
                "duelle": round(s["h2h"]["schnitt"], 2), "anstoss": s["anstoss"].isoformat()})

    archiv = h.setdefault("kombis", {})
    test = h.setdefault("quotentest", {})
    for tag, optionen in tage.items():
        gespeichert = test.setdefault(tag.isoformat(), {})
        belegt = {k["key"] for k in gespeichert.values()}
        auswahl = {}
        for n in (2, 3, 4):
            for art, anzahl25 in zip(ARTEN, (0, n, n//2)):
                if n == 4 and art != "Gemischt":
                    continue
                beste = None
                for a in combinations(optionen[2], n - anzahl25):
                    for b in combinations(optionen[3], anzahl25):
                        tipps = a + b
                        zeiten = [datetime.fromisoformat(t["anstoss"]) for t in tipps]
                        abstand = max(zeiten) - min(zeiten)
                        if abstand > MAX_ABSTAND:
                            continue
                        teams = {h["spiele"][t["id"]][seite] for t in tipps for seite in ("heim", "gast")}
                        if len(teams) != 2*n or len({t["id"] for t in tipps}) != n:
                            continue
                        key = "|".join(sorted(f'{t["id"]}-{t["grenze"]}' for t in tipps))
                        quote = preis(tipps)
                        staerken = sum(t["wert"] for t in tipps)
                        # Parallelvergleich ohne Bevorzugung der regulären Zielquote.
                        band = quotentest.bereich(quote)
                        if band and band not in gespeichert and key not in belegt:
                            prioritaet = (-abstand, staerken / n, key)
                            if band not in auswahl or prioritaet > auswahl[band][0]:
                                auswahl[band] = prioritaet, quote, tipps
                        rang = (-abweichung(quote), -abstand, staerken, key)
                        if beste is None or rang > beste[0]:
                            beste = rang, tipps
                if beste:
                    rang, tipps = beste
                    archiv.setdefault(rang[-1], {"art": art, "stand": jetzt.isoformat(), "datenstand": stand or jetzt.isoformat(),
                        "tipps": sorted(tipps, key=lambda x: datetime.fromisoformat(x["anstoss"])), "quote": preis(tipps)})

        for band, (rang, quote, tipps) in auswahl.items():
            gespeichert[band] = {"key": rang[-1], "quote": quote, "stand": jetzt.isoformat(),
                                 "tipps": [{"id": t["id"], "grenze": t["grenze"]} for t in tipps]}
        if not gespeichert:
            del test[tag.isoformat()]


def status(h, kombi):
    offen = False
    verfehlt = False
    for t in kombi["tipps"]:
        spiel = h["spiele"][t["id"]]
        if spiel.get("ausgefallen"):
            return "Entfallen"
        if spiel["ergebnis"] is None:
            offen = True
        elif sum(spiel["ergebnis"]) < t["grenze"]:
            verfehlt = True
    if verfehlt:
        return "Verfehlt"
    return "Offen" if offen else "Getroffen"


def passt(k, zone):
    zeiten = [datetime.fromisoformat(t["anstoss"]).astimezone(zone) for t in k["tipps"]]
    start, ende = min(zeiten), max(zeiten)
    return start.date() == ende.date() and ende.astimezone(timezone.utc) - start.astimezone(timezone.utc) <= MAX_ABSTAND


def ansicht(h, zone):
    def datum(utc):
        return datetime.fromisoformat(utc).astimezone(zone).strftime("%d.%m.%Y %H:%M")

    def zeiten(k):
        return sorted(datetime.fromisoformat(t["anstoss"]).astimezone(zone) for t in k["tipps"])

    def zeitfenster(k):
        start, *_, ende = zeiten(k)
        if start.date() != ende.date():
            return f"{start:%d.%m. %H:%M} bis {ende:%d.%m. %H:%M}"
        return f"{start:%d.%m.%Y · %H:%M}" + (f"–{ende:%H:%M}" if start != ende else " · zeitgleich")

    liste = sorted(h.get("kombis", {}).values(), key=lambda k: k["stand"], reverse=True)
    alt = [k for k in liste if not passt(k, zone)]
    liste = [k for k in liste if passt(k, zone)]
    zahlen = Counter(status(h, k) for k in liste)
    fertig = zahlen["Getroffen"] + zahlen["Verfehlt"]
    rate = f'{zahlen["Getroffen"]/fertig:.0%}' if fertig else "–"
    ziel = str(ZIELQUOTE).replace(".", ",")
    teile = [f'<div class="werte"><div><span>Offen</span>{zahlen["Offen"]}</div>'
             f'<div><span>Getroffen</span>{zahlen["Getroffen"]}/{fertig}</div>'
             f'<div><span>Trefferquote</span>{rate}</div></div>',
             f'<p class="leise"><strong class="hit">Zielquote {ziel}</strong> · Gleicher Spieltag · höchstens 3 Stunden zwischen den Anpfiffen · Berliner Zeit</p>',
             '<details><summary>Wie wird ausgewählt?<b></b></summary>'
             f'<p>Je Spieltag, Lauf, Typ und Länge wählen wir die Gesamtquote, die {ziel} am nächsten liegt. '
             'Abweichungen nach oben und unten zählen gleich. Bei gleichem Abstand zählen zuerst die engeren '
             'Anstoßzeiten, dann die Statistik. Kein Team kommt doppelt vor.</p>'
             '<p>Zweier und Dreier können reine oder gemischte Kombis sein. Gemischte enthalten einmal Über 2,5. '
             'Vierer enthalten zweimal Über 1,5 und zweimal Über 2,5. Nur Spiele mit passenden Quoten zählen.</p>'
             '<p>Die Gesamtquote ist das Produkt der gespeicherten Einzelquoten. Keine Live-Quote. '
             'Alle Tipps müssen nach 90 Minuten passen. Kombis können sich überschneiden.</p>'
             '<p>Die Rangfolge gewichtet die Summe der Torschnitte mit 40 %, den Schnitt direkter Duelle '
             'mit 25 %, die Summe der Gegentorschnitte mit 20 % und die Torhäufigkeit mit 15 %. '
             'Die drei Torschnitte zählen bis maximal fünf. Die Gewichtung ist eine Annahme, keine '
             'Erfolgswahrscheinlichkeit. Die erste gespeicherte Auswahl bleibt erhalten.</p></details>']
    teile.append(quotentest.ansicht(h))
    if fertig:
        teile.append('<details><summary>Bilanz nach Kombiart<b></b></summary>')
        for art in ARTEN:
            for n in (2, 3, 4):
                gruppe = [k for k in liste if k["art"] == art and len(k["tipps"]) == n]
                bilanz = Counter(status(h, k) for k in gruppe)
                k = bilanz["Getroffen"]
                m = k + bilanz["Verfehlt"]
                if m:
                    teile.append(f'<p>{n}er · {art} · {k}/{m} getroffen ({k/m:.0%})</p>')
        teile.append('</details>')
    aktuell = [k for k in liste if status(h, k) == "Offen"]
    if len(aktuell) > 1:
        gemeinsam = set.intersection(*({t["id"] for t in k["tipps"]} for k in aktuell))
        for key in sorted(gemeinsam):
            s = h["spiele"][key]
            teile.append(f'<p class="leise">In allen offenen Kombis enthalten: '
                         f'{e(s["heim"])} – {e(s["gast"])}.</p>')
    if not liste:
        teile.append('<p>Noch keine passenden Kombinationen mit Quoten.</p>')
    for titel, gruppe in (("Offene Kombis", sorted(aktuell, key=lambda k: (zeiten(k)[0].date(), abweichung(k["quote"]), zeiten(k)))),
                          ("Verlauf", [k for k in liste if status(h, k) != "Offen"]),
                          ("Frühere Auswahl", alt)):
        if not gruppe:
            continue
        if gruppe is alt:
            teile.append(f'<details><summary>Frühere Auswahl ({len(alt)})<b></b></summary>'
                         '<p class="leise">Außerhalb des neuen Zeitfensters. Separat archiviert und oben nicht mitgezählt.</p>')
        else:
            teile.append(f'<h3>{titel}</h3>')
        for k in gruppe:
            teile.append(f'<details><summary><span class="teams">{len(k["tipps"])}er · {e(k["art"])}'
                         f'<small>{status(h, k)} · {zeitfenster(k)}</small></span>'
                         f'<b class="quote"><small>Gesamtquote</small>{k["quote"].replace(".", ",")}</b></summary>')
            info = f'Benötigt {100/float(k["quote"]):.2f} %'
            if all(t.get("modell_v1") for t in k["tipps"]):
                p = prod(t["modell_v1"] for t in k["tipps"])
                info += f' · Testmodell {100*p:.2f} % bei unabhängigen Spielen'
            teile.append('<p class="leise">' + info.replace(".", ",") + '</p>')
            for t in k["tipps"]:
                s = h["spiele"][t["id"]]
                erg = s["ergebnis"]
                info = "Entfallen" if s.get("ausgefallen") else "Offen"
                if erg is not None:
                    info = f'{erg[0]}:{erg[1]} ' + ("✓" if sum(erg) >= t["grenze"] else "✗")
                text = f'Über {t["grenze"]-1},5 · Quote {t["quote"]:.2f}'.replace(".", ",")
                werte = f'Ø-Summe {t["summe"]:.2f} · Ø Duelle {t["duelle"]:.2f}'.replace(".", ",")
                teile.append(f'<p><small>{datum(t["anstoss"])} · {e(s["liga"])}</small><br>'
                             f'<b>{e(s["heim"])} – {e(s["gast"])}</b><br>'
                             f'<span class="hit">{text}</span> · {info}<br><small>{werte}</small></p>')
            teile.append(f'<p class="leise">Datenstand {datum(k["datenstand"])} · '
                         f'Gespeichert {datum(k["stand"])}</p></details>')
        if gruppe is alt:
            teile.append('</details>')
    return '<div class="tab" hidden id="t-kombis">' + "".join(teile) + '</div>'
