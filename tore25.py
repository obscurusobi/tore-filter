"""Kalibrierung der Über-2,5-Prognosen auf früheren Kandidaten."""

from functools import lru_cache
import backtest


def lernen(paare):
    # Kleinste Quadrate, Steigung auf 0 bis 1 beschränkt.
    if not paare:
        return 0, 0, 1
    x = sum(p for p, _ in paare) / len(paare)
    y = sum(k for _, k in paare) / len(paare)
    streuung = sum((p - x) ** 2 for p, _ in paare)
    kovarianz = sum((p - x) * (k - y) for p, k in paare)
    return x, y, max(0, min(1, kovarianz / streuung)) if streuung > 1e-12 else 0


def anwenden(p, modell):
    x, y, faktor = modell
    return max(0, min(1, y + faktor * (p - x)))


def pruefen(saisons):
    vorher, test = [], []
    for jahr in sorted(saisons):
        modell = lernen(vorher)
        if vorher:
            for p, k in saisons[jahr]:
                test.append(
                    dict(
                        saison=jahr,
                        p=p,
                        neu=anwenden(p, modell),
                        basis=modell[1],
                        hit=k,
                    )
                )
        vorher.extend(saisons[jahr])
    return lernen(vorher), test


@lru_cache(maxsize=1)
def archiv(form, h2h, auswahl, poisson):
    saisons = {}
    for r, ha, hb, duelle in backtest.zeitreihe(backtest.laden(), "2022-23"):
        a = form(ha, r["heim"], r["gast"])
        b = form(hb, r["gast"], r["heim"])
        if not a or not b or not auswahl(a, b, h2h(duelle))[1]:
            continue
        p = poisson(a["schnitt"] + b["schnitt"], 2.5)
        k = int(int(r["tore_heim"]) + int(r["tore_gast"]) >= 3)
        saisons.setdefault(r["saison"], []).append((p, k))
    return pruefen(saisons)
