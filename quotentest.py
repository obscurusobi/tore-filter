"""Unabhängiger Vergleich mit festem simuliertem Geldeinsatz pro Spieltag und Quotenbereich."""
from decimal import Decimal

EINSATZ = Decimal("5")
BEREICHE = {
    "1.30": "1,30–1,49", "1.50": "1,50–1,69", "1.70": "1,70–1,89",
    "1.90": "1,90–2,09", "2.10": "2,10–2,49", "2.50": "ab 2,50",
}


def bereich(quote):
    wert = Decimal(quote)
    return next((b for b in reversed(BEREICHE) if wert >= Decimal(b)), None)


def bilanz(h, band):
    saldo = hoch = rueckgang = Decimal(0)
    n = treffer = offen = serie = laengste = 0
    for _, tag in sorted(h.get("quotentest", {}).items()):
        if band not in tag:
            continue
        k = tag[band]
        spiele = [(h["spiele"][t["id"]], t["grenze"]) for t in k["tipps"]]
        if any(s.get("ausgefallen") for s, _ in spiele):
            continue
        if any(s.get("ergebnis") is None for s, _ in spiele):
            offen += 1
            continue
        n += 1
        saldo -= EINSATZ
        if all(sum(s["ergebnis"]) >= grenze for s, grenze in spiele):
            treffer += 1
            saldo += EINSATZ * Decimal(k["quote"])
            serie = 0
        else:
            serie += 1
            laengste = max(laengste, serie)
        hoch = max(hoch, saldo)
        rueckgang = max(rueckgang, hoch - saldo)
    return dict(n=n, treffer=treffer, offen=offen, saldo=saldo, serie=laengste,
                rueckgang=rueckgang, roi=saldo / (n * EINSATZ) if n else None)


def ansicht(h):
    def zahl(text):
        return text.replace(".", ",")

    zeilen = []
    gesamt = offen = 0
    for band, name in BEREICHE.items():
        b = bilanz(h, band)
        n, k = b["n"], b["treffer"]
        gesamt += n
        offen += b["offen"]
        farbe = "ok" if b["saldo"] > 0 else "nein" if b["saldo"] < 0 else ""
        werte = [name, str(n), str(b["offen"])]
        werte += [zahl(f"{k}/{n} · {k/n:.1%}"), zahl(f'{b["saldo"]:+.2f} €'),
                  zahl(f'{b["roi"]:+.1%}'), str(b["serie"]), zahl(f'{b["rueckgang"]:.2f} €')] if n else ["–"] * 5
        zeilen.append((werte, farbe))
    titel = ["Quote", "Fertig", "Offen", "Treffer", "Bilanz", "Rendite", "Verlustserie", "Rückgang"]
    teile = [f'<details class="quotentest"><summary><span class="teams">Quotenvergleich · {EINSATZ} € je Kombi'
             f'<small>Simulation · {gesamt} ausgewertet · {offen} offen</small></span><b></b></summary>']
    if not gesamt:
        teile.append('<p>Die ersten Werte erscheinen, sobald alle Endstände einer Testkombi vorliegen.</p>')
    teile.append('<table aria-label="Simulation nach Gesamtquote"><thead><tr>' +
                 ''.join(f'<th scope="col">{t}</th>' for t in titel) + '</tr></thead><tbody>')
    for werte, farbe in zeilen:
        teile.append(f'<tr><th scope="row">{werte[0]}</th>')
        for i, wert in enumerate(werte[1:], 1):
            klasse = farbe if i in (4, 5) else ""
            teile.append(f'<td data-titel="{titel[i]}" class="{klasse}">{wert}</td>')
        teile.append('</tr>')
    teile.append('</tbody></table><p class="leise">Pro Tag und Bereich zählt die erste gespeicherte Testkombi. '
                 'Vorrang haben enge Anstoßzeiten, dann die höchste durchschnittliche Spielbewertung. '
                 'Die Zielquote 2,00 gilt hier nicht. Spiele können sich überschneiden.</p>'
                 '<p class="leise">Rendite = Bilanz geteilt durch simulierte Einsätze. Verlustserie = längste Folge '
                 'verlorener Kombis. Rückgang = größter Verlust seit einem Zwischenhoch, beginnend bei 0 €. '
                 'Gezählt wird nach Spieltag. Offene und entfallene Kombis bleiben unberücksichtigt. '
                 'Wenige Ergebnisse sind wenig aussagekräftig.</p></details>')
    return "".join(teile)
