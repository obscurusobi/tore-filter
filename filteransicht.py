"""Unterreiter für die neuen Filter. Nutzt die vorhandenen Styles der Webseite."""
from datetime import datetime
from html import escape as e

from filterlogik import getroffen, profil


def auswahl():
    return ('<div class="day-pills" role="group" aria-label="Tippart">'
            '<button data-art="ueber" aria-pressed="true">Über</button>'
            '<button data-art="team" aria-pressed="false">Mannschaftstore</button>'
            '<button data-art="unter" aria-pressed="false">Unter</button></div>')


def zahl(x):
    return f"{x:.2f}".replace(".", ",")


def titel(s, key):
    if key in ("heim", "gast"):
        return f'{e(s[key])} · Über 1,5 eigene Tore'
    return "Unter " + key.replace(".", ",") + " Tore"


def karten(s):
    """Je eine Karte pro Tippart, auch wenn beide Teams oder mehrere Linien passen."""
    for art in ("team", "unter"):
        gruende = []
        for key, stufe in s["tipps"].items():
            if (key in ("heim", "gast")) != (art == "team"):
                continue
            if art == "team":
                a, b = (s["a"], s["b"]) if key == "heim" else (s["b"], s["a"])
                angriff, abwehr = profil(a), profil(b)
                grund = (f'{stufe} · Ø {zahl(angriff["eigene"])} eigene Tore · '
                         f'{angriff["doppelt"]}/{len(a["spiele"])} mit mindestens zwei Toren. '
                         f'Gegner: Ø {zahl(abwehr["gegner"])} Gegentore · '
                         f'{abwehr["kassiert"]}/{len(b["spiele"])} mit mindestens zwei Gegentoren.')
            else:
                haeufig = [sum(x["eigene"] + x["fremde"] < float(key) for x in f["spiele"])
                           for f in (s["a"], s["b"])]
                grund = (f'Unter der Grenze: {haeufig[0]}/{len(s["a"]["spiele"])} beim Heimteam, '
                         f'{haeufig[1]}/{len(s["b"]["spiele"])} beim Gastteam.')
            gruende.append((titel(s, key), grund))
        if not gruende:
            continue
        kurz = " · ".join(t for t, _ in gruende)
        info = "".join(f'<p><b>{t}</b><br>{g}</p>' for t, g in gruende)
        for key, f, ort in (("heim", s["a"], "zu Hause"), ("gast", s["b"], "auswärts")):
            werte = profil(f)
            lokal = s["ort"][key]
            detail = (f'Ø {zahl(lokal["schnitt"])} eigene Tore in den letzten {len(lokal["spiele"])} Spielen'
                      if lokal else "zu wenige Spiele")
            info += (f'<p><b>{e(s[key])}</b> · Ø {zahl(werte["eigene"])} eigene Tore, '
                     f'{zahl(werte["gegner"])} Gegentore, {zahl(werte["gesamt"])} gesamt<br>'
                     f'<small>{ort.capitalize()}: {detail}</small></p><ul>')
            info += "".join(f'<li>{x["datum"][8:]}.{x["datum"][5:7]}. · '
                            f'<b>{x["eigene"]}:{x["fremde"]}</b> gegen {e(x["gegner"])}</li>'
                            for x in f["spiele"]) + "</ul>"
        if s["h2h"]:
            info += f'<b>Direkte Duelle · Ø {zahl(s["h2h"]["schnitt"])}</b><ul>'
            info += "".join(f"<li>{e(x)}</li>" for x in s["h2h"]["spiele"]) + "</ul>"
        yield art, kurz, info


def bilanz(h, zone):
    gruppen = {}
    for s in h.get("filterspiele", {}).values():
        if s.get("ausgefallen"):
            continue
        for key, tipp in s["tipps"].items():
            gruppe = tipp["stufe"] if key in ("heim", "gast") else key
            gruppen.setdefault(gruppe, []).append((s, key))
    teile = []
    for art, auswahl_keys in (("team", ("Standard", "Streng")), ("unter", ("3.5", "2.5", "1.5"))):
        teile.append(f'<div data-bilanz="{art}" hidden>')
        teile.append('<p class="leise">Pro Auswahl zählt der erste gespeicherte Tipp. '
                     'Maßgeblich ist das Ergebnis nach 90 Minuten.</p>')
        for gruppe in auswahl_keys:
            tipps = gruppen.get(gruppe, [])
            fertig = [(s, k) for s, k in tipps if s["ergebnis"] is not None]
            k = sum(getroffen(key, s["ergebnis"]) for s, key in fertig)
            rate = f"{k / len(fertig):.0%}" if fertig else "–"
            label = gruppe if art == "team" else "Unter " + gruppe.replace(".", ",")
            teile.append(f'<details><summary><span>{label}<small>{k} von {len(fertig)} getroffen · '
                         f'{len(tipps)-len(fertig)} offen</small></span><b class="quote">{rate}</b></summary>')
            if not tipps:
                teile.append('<p class="leise">Noch keine Tipps gespeichert.</p>')
            for s, key in sorted(tipps, key=lambda x: x[0]["anstoss"], reverse=True):
                zeit = datetime.fromisoformat(s["anstoss"]).astimezone(zone)
                erg = s["ergebnis"]
                status = "Offen" if erg is None else (
                    ("✓" if getroffen(key, erg) else "✗") + f" {erg[0]}:{erg[1]}")
                teile.append(f'<p>{zeit:%d.%m.%Y} · {e(s["heim"])} – {e(s["gast"])} · <b>{status}</b>'
                             f'<br><small>{titel(s, key)}</small></p>')
            teile.append("</details>")
        teile.append("</div>")
    return "".join(teile)
