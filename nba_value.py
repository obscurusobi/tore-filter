"""Prospektiver Quotenvergleich auf identischen Zweiwegmärkten."""
import nba_fehler
from datetime import datetime, timedelta

zeit = datetime.fromisoformat


def strategie_a(x, punkte):
    return (x["markt"] == "Unter" and 1.90 <= x["quote"] <= 2.50
            and x["ev"] >= 5 and punkte is not None
            and punkte * 100 <= x["linie"] * 95)


def strategien_bc(q, ev, z, m):
    if z["n"] < 3 or ev <= 0:
        return []
    codes = []
    if (1.50 <= q <= 2.50 and ev >= 20 and m.get("defense") is not None
            and m.get("liga") is not None and m["defense"] > m["liga"]):
        codes.append("B")
    if z["fehler"] <= 3:
        codes.append("C")
    return codes


def sichern(h, jetzt):
    archiv = h.setdefault("valueArchiv", {})
    strategie = h.setdefault("valueA", {})
    vorher = h.get("valueLive", [])
    frisch = h.get("einsatz", {}).get("stand")
    tipps = h.get("tipps", [])
    index = {(t["spiel"], t["id"], t["markt"], t["linie"]): t for t in tipps}
    live = []
    test = []
    fehler = nba_fehler.historie(tipps)
    vergleich = h.setdefault("fehlerArchiv", {})
    getrennt = {k: h.setdefault("value"+k, {}) for k in "BC"}
    anders = False
    for (spiel, pid, markt, linie), t in index.items():
        key = spiel + "|" + str(pid)
        eintraege = [a[key] for a in (archiv, strategie, vergleich, *getrennt.values()) if key in a]
        if zeit(t["zeit"]) <= jetzt:
            for alt in eintraege:
                if ("wert" not in alt and "wert" in t
                        and (markt == "DD") == (alt["markt"] == "DD")):
                    alt["wert"] = t["wert"]
                    anders = True
            continue
        if not t.get("pulse"):
            continue
        gegen = index.get((spiel,pid,"Unter" if markt=="Über" else "Über",linie), {})
        paare = []
        for b, reihe in t["pulse"].items():
            q = t["kurse"].get(b)
            stand = t.get("pulseZeit", {}).get(b, reihe[-1][0])
            if not q or q != reihe[-1][1] or zeit(stand)>jetzt:
                continue
            for alt in eintraege:
                if ((markt,linie,b)==(alt["markt"],alt["linie"],alt["buch"])
                        and zeit(stand)>zeit(alt.get("letzterStand",alt["stand"]))):
                    alt.update(letzteQuote=q, letzterStand=stand)
                    anders = True
            if markt == "DD":
                u = t.get("nein", {}).get(b)
            else:
                u = gegen.get("kurse", {}).get(b)
                andere = gegen.get("pulse", {}).get(b)
                if not andere or gegen.get("pulseZeit", {}).get(b,andere[-1][0])!=stand:
                    continue
            if u and u>1 and jetzt-zeit(stand)<=timedelta(hours=4):
                paare.append((q,b,u,stand))
        p = (t.get("matchup") or {}).get("wert")
        if (not paare or not p or not frisch or jetzt-zeit(frisch)>timedelta(hours=4)
                or pid in h["einsatz"].get("status",{}) or t.get("alt")):
            continue
        q,b,u,stand = max(paare)
        ev = round(p*q-100, 4)
        x = {k:t[k] for k in ("spiel","id","markt","linie","zeit","name","team","teams")}
        x.update(buch=b, quote=q, gegen=u, modell=p, ev=ev, kurszeit=stand,
                 marktwert=100*u/(q+u), marge=100*(1/q+1/u-1))
        z = nba_fehler.vergleich(t, fehler)
        if z:
            x["analyse"] = z
            neu = round(z["wert"]*q-100,4)
            if neu > 0:
                codes = strategien_bc(q, neu, z, t["matchup"])
                test.append(dict(x,strategienBC=codes,modell=z["wert"],ev=neu,original=p,originalEV=ev))
        if ev <= 0:
            continue
        if strategie_a(x, t["matchup"].get("punkte")):
            x.update(strategieA=True, prognose=t["matchup"]["punkte"])
        live.append(x)
    live.sort(key=lambda x:(-x["ev"],x["zeit"],x["name"]))
    for x in live:
        key = x["spiel"]+"|"+str(x["id"])
        if x.get("strategieA") and key not in strategie:
            strategie[key] = dict(x,stand=jetzt.isoformat())
            anders = True
        if key not in archiv:
            archiv[key] = dict(x,stand=jetzt.isoformat())
            anders = True
    test.sort(key=lambda x:(-x["ev"],x["zeit"],x["name"]))
    for x in test:
        key = x["spiel"]+"|"+str(x["id"])
        for k in x["strategienBC"]:
            if key not in getrennt[k]:
                getrennt[k][key] = dict(x,stand=jetzt.isoformat())
                anders = True
        if key not in vergleich:
            vergleich[key] = dict(x,stand=jetzt.isoformat())
            anders = True
    anders = anders or h.get("fehlerLive") != test
    h["fehlerLive"]=test
    h["valueLive"]=live
    return anders or vorher!=live
