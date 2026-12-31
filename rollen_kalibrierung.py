"""Monatliche logistische Kalibrierung der Über-Punkte-Rollenprognose."""
from math import exp, log
from datetime import datetime


def logit(p):
    p = max(.01, min(.99, p/100))
    return log(p/(1-p))


def fit(daten):
    # Newton-Verfahren, schwache Regularisierung zur unveränderten Prognose.
    a, b = 0., 1.
    for _ in range(25):
        ga, gb = 2*a, 2*(b-1)
        aa, ab, bb = 2., 0., 2.
        for x, y in daten:
            p = 1/(1+exp(-a-b*x))
            v = p*(1-p)
            ga += p-y
            gb += x*(p-y)
            aa += v
            ab += x*v
            bb += x*x*v
        det = aa*bb-ab*ab
        na = a-(bb*ga-ab*gb)/det
        nb = b-(aa*gb-ab*ga)/det
        if nb < 0:
            nb = 0
            na = a-(ga-ab*b)/aa
        if abs(a-na)+abs(b-nb)<1e-9:
            break
        a, b = na, nb
    return a, b


def wert(p, parameter):
    a, b = parameter
    return round(100/(1+exp(-a-b*logit(p))), 1)


def ruecktest(archiv, prognosen):
    monate = {}
    for t in archiv:
        key = t["spiel"]+"|"+t["id"]
        if key in prognosen and t.get("wert") is not None and t["wert"] != t["linie"]:
            monate.setdefault(t["spiel"][:7], []).append((key, prognosen[key][0], t["wert"]>t["linie"]))
    daten, test = [], {}
    for monat in sorted(monate):
        parameter = fit(daten) if len(daten)>=90 else None
        for key, p, treffer in monate[monat]:
            if parameter:
                test[key] = wert(p, parameter)
            daten.append((logit(p), treffer))
    return test, fit(daten)


def sichern(tipps, jetzt, parameter):
    neu = False
    for t in tipps:
        if t.get("markt")!="Über" or datetime.fromisoformat(t["zeit"])<=jetzt:
            continue
        p = (t.get("offensive") or {}).get("rolle")
        q = wert(p, parameter) if p is not None and t.get("goldBasis") else None
        if q != t.get("rolleKalibriert"):
            neu = True
            if q is None:
                t.pop("rolleKalibriert", None)
            else:
                t["rolleKalibriert"] = q
    return neu
