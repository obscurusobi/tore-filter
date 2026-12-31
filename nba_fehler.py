"""Spielerfehler nur aus früheren abgerechneten NBA-Tagen."""
from datetime import datetime
from statistics import NormalDist, mean
from zoneinfo import ZoneInfo

OST = ZoneInfo("America/New_York")


def tag(t):
    return datetime.fromisoformat(t["zeit"]).astimezone(OST).date()


def historie(tipps):
    spiele = {}
    for t in tipps:
        m = t.get("matchup") or {}
        stand = t.get("prognoseStand") or t.get("stand")
        if (t["markt"] == "DD" or t.get("wert") is None or m.get("punkte") is None
                or not stand or datetime.fromisoformat(stand) >= datetime.fromisoformat(t["zeit"])):
            continue
        tage = spiele.setdefault(t["id"], {})
        datum = tag(t)
        if datum not in tage or stand > tage[datum][0]:
            tage[datum] = stand, t["wert"] - m["punkte"]
    return spiele


def vergleich(t, spiele):
    m = t.get("matchup") or {}
    if t["markt"] == "DD" or m.get("punkte") is None or not m.get("wert"):
        return None
    bis = tag(t)
    tage = spiele.get(t["id"], {})
    fehler = [tage[d][1] for d in sorted(tage,reverse=True) if d < bis][:20]
    n = len(fehler)
    if n < 3:
        return None
    mae = mean(map(abs,fehler))
    korrektur = sum(fehler)/(n+5)
    punkte = max(0,m["punkte"]+korrektur)
    richtung = 1 if t["markt"]=="Über" else -1
    delta = richtung*(m["punkte"]-t["linie"])
    # Historische Streuung aus dem gespeicherten Normalverteilungsanteil zurückrechnen.
    anteil = m.get("anteil",0)/100
    sigma = max(4,mae*1.2533)
    if 0 < anteil < 1 and anteil != .5:
        sigma = max(4,delta/NormalDist().inv_cdf(anteil))
    neu = richtung*(punkte-t["linie"])
    wert = m["wert"]+40*(NormalDist().cdf(neu/sigma)-NormalDist().cdf(delta/sigma))
    return dict(n=n,fehler=mae,bias=mean(fehler),punkte=punkte,
                wert=round(max(0,min(100,wert)),1),abstand=neu)
