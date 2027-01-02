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
    alternativen = h.setdefault("alternativenArchiv", {})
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
    heat = {k:h.setdefault("heat"+k,{}) for k in "ABCDEFGHIJKLMN0123456789"}
    auswahl, cache = {}, {}
    anders = False
    for (spiel, pid, markt, linie), t in index.items():
        key = spiel + "|" + str(pid)
        eintraege = [a[key] for a in (archiv, strategie, vergleich, *getrennt.values(), *heat.values()) if key in a]
        alt_key = alternativ_key(t)
        for sammlung in (alternativen, *(h.get(k,{}) for k in ("multiA","multiB","multiC","multiD","multiTraining")), *(h.get("alt"+k,{}) for k in "ABC")):
            if alt_key in sammlung:
                eintraege.append(sammlung[alt_key])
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
        kandidaten = list(heat_tipps(h,x,cache,t))
        for y in kandidaten + list(minuten_tipps(t,x,kandidaten)) + list(stil_tipps(t,x,kandidaten)):
            gruppe=y["heat"], key
            if gruppe not in auswahl or y["ev"]>auswahl[gruppe]["ev"]:
                auswahl[gruppe]=y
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
    for (k,key),y in list(auswahl.items()):
        if not k.isdigit():
            continue
        datum = nba_fehler.tag(y).isoformat()
        plan = h.setdefault("modellPlan", {})
        if datum not in plan:
            plan[datum] = modellwahl(heat,plan,datum)
            anders = True
        if k == plan[datum]:
            auswahl["L",key] = dict(y,heat="L")
    for (k,key),y in auswahl.items():
        if key not in heat[k]:
            heat[k][key]=dict(y,stand=jetzt.isoformat())
            anders=True
    liste=sorted((y for (k,_),y in auswahl.items() if not k.isdigit()),key=lambda x:(x["zeit"],-x["ev"]))
    anders = anders or h.get("heatLive")!=liste
    h["heatLive"]=liste
    h["valueLive"]=live
    return alternativen_sichern(h, jetzt) or anders or vorher!=live


def alternativ_key(t):
    return "|".join((t["spiel"], str(t["id"]), t["markt"], str(float(t["linie"])) if t.get("linie") is not None else "DD"))


def alternativen_sichern(h, jetzt, nachtrag=False):
    """Erstes Signal je Wettlinie, nur bei leerem führenden Bestfilter."""
    stand = h.get("einsatz", {}).get("stand")
    if not stand or jetzt-zeit(stand)>timedelta(hours=4):
        return False
    offen = {alternativ_key(t):t for t in h["tipps"] if zeit(t["zeit"])>jetzt}
    pausiert = any(t.get("bestfilter") for t in offen.values())
    archiv = h.setdefault("alternativenArchiv", {})
    neu = {}
    for feld in ("valueLive","fehlerLive","heatLive"):
        for x in h.get(feld, []):
            key = alternativ_key(x)
            if (key not in offen or x["quote"]<=1 or
                    not timedelta(0)<=jetzt-zeit(x["kurszeit"])<=timedelta(hours=4)):
                continue
            if feld=="heatLive":
                codes = ["heat"+x["heat"]]
            elif feld=="fehlerLive":
                codes = ["value"+k for k in x.get("strategienBC",[])]
            else:
                codes = ["valueA"] if x.get("strategieA") else []
            if not codes:
                continue
            eintrag = neu.setdefault(key,dict(x,stand=jetzt.isoformat(),signale={},nachtrag=nachtrag))
            for code in codes:
                eintrag["signale"][code] = x["modell"]
    anders = mehrfach_sichern(h,neu,offen,jetzt)
    if pausiert:
        return anders
    for key,x in neu.items():
        if key not in archiv:
            archiv[key] = x
            anders = True
        for k,p in alternativ_varianten(offen[key],x).items():
            gruppe = h.setdefault("alt"+k,{})
            if key not in gruppe:
                gruppe[key] = dict(x,modell=p,ev=round(p*x["quote"]-100,4),
                                   startAlt=(offen[key].get("minutenTest") or {}).get("start"))
                anders = True
    return anders


def alternativ_varianten(t,x):
    codes = {}
    if len(x["signale"])>=2:
        codes["A"] = x["modell"]
    stil = (t.get("duellTest") or {}).get("stil")
    if stil and ((t.get("minutenTest") or {}).get("start") or 0)>=40:
        for k,i in (("B",2),("C",1)):
            p = stil["chancen"][i]
            if (k=="C" or "A" in codes) and round(p*x["quote"]-100,4)>0:
                codes[k] = p
    return codes


def wurfprofil(h, x, n, cache):
    """Wie die kombinierte Karte, nur abgeschlossene Tage vor dem Spiel."""
    tag = nba_fehler.tag(x).isoformat()
    team = next((k for k in x["teams"] if k != x["team"]), None)
    if (tag,n) not in cache:
        teams = {}
        liga = [0]*6
        anzahl = 0
        for name, spiele in h.get("gegnerOrte", {}).items():
            reihe = [w for datum,w in spiele if datum < tag][:n]
            if not reihe:
                continue
            punkte = [0]*6
            for spiel in reihe:
                for a,b,p,i in spiel:
                    if abs(a)<=250 and -52.5<=b<=417.5:
                        punkte[i]+=p
                        liga[i]+=p
            teams[name]=[p/len(reihe) for p in punkte]
            anzahl+=len(reihe)
        cache[tag,n]=teams, [p/anzahl for p in liga] if anzahl else []
    teams, liga = cache[tag,n]
    if team not in teams or len(teams)<30 or not all(liga):
        return None
    import wurfzonen
    reihe = [w for datum,w in h.get("wurfOrte",{}).get(x["id"],[]) if datum<tag][:n]
    orte = [wurfzonen.zone(a,b,3 if (abs(a)>=220 and b<=92 or a*a+b*b>=237.5**2) else 2)
            for spiel in reihe for a,b,_ in spiel if abs(a)<=250 and -52.5<=b<=417.5]
    if len(orte)<30:
        return None
    return 100*sum(teams[team][i]/liga[i]-1 for i in orte)/len(orte),len(orte)


def heat_tipps(h, x, cache, t=None):
    if x["markt"]!="Über":
        return
    q=x["quote"]
    for k in "ABC":
        p=x["analyse"]["wert"] if k=="C" and x.get("analyse") else x["modell"]
        ev=round(p*q-100,4)
        if k=="B":
            if q>2 or p<60 or ev<=0:
                continue
        elif q>3.15 or (k=="A" and q<1.50) or ev<15 or p-x["marktwert"]<10:
            continue
        n=10 if k=="B" else 5
        wert=wurfprofil(h,x,n,cache)
        if wert and wert[0]>=2.5:
            yield dict(x,heat=k,modell=p,ev=ev,zone=wert[0],wuerfe=wert[1],fenster=n)

    if q>3.15 or x.get("marge",999)>8+1e-10:
        return
    wert=wurfprofil(h,x,5,cache)
    if not wert or wert[0]<2.5:
        return
    import nba_duell
    a=(t or {}).get("duellTest")
    for k in "DEF":
        if k=="F":
            p=x["modell"]
            if q<1.5 or p-x["marktwert"]<10 or round(p*q-100,4)<15:
                continue
        else:
            if not a or wert[0]<(7.5 if k=="D" else 5) or (k=="D" and not a.get("id")):
                continue
            p=nba_duell.prognose(t,a,a["zone"]+(a["duell"] if k=="D" else 0))
        ev=round(p*q-100,4)
        if ev>0:
            yield dict(x,heat=k,modell=p,ev=ev,zone=wert[0],wuerfe=wert[1],fenster=5)


def minuten_tipps(t, x, kandidaten):
    """Feste Dezember-Regeln je Linie vor der Auswahl nach neuem EV."""
    a = t.get("minutenTest")
    if not a:
        return
    v = a.get("verlauf")
    if v and x["quote"]>=1.5:
        p = v["chancen"][1]
        ev = round(x["quote"]*p-100,4)
        for y in kandidaten:
            if y["heat"]=="D":
                code = "J"
            elif y["heat"]=="F" and a["start"]>=40 and p-x["marktwert"]>=10:
                code = "K"
            else:
                continue
            if ev>0:
                yield dict(y,heat=code,modell=p,ev=ev,basisChance=y["modell"],
                           startChance=a["start"],testMinuten=a["minuten"],
                           testStreuung=a["streu"],offensivPunkte=v["punkte"][1])
    if a["start"] < 40:
        return
    q = x["quote"]
    def signal(k, basis, original):
        p = a["chancen"][1 if k=="I" else 0]
        return dict(basis, heat=k, modell=p, ev=round(q*p-100,4),
                    basisChance=original, startChance=a["start"],
                    testMinuten=a["minuten"], testStreuung=a["streu"])
    for y in kandidaten:
        if y["heat"]=="D" and q>=1.5:
            neu = signal("G",y,y["modell"])
            if neu["ev"]>0:
                yield neu
    m = t["matchup"]
    if (strategie_a(x,m.get("punkte")) and x["marge"]<=8
            and round(x["linie"]-a["punkte"],6)>=1):
        neu = signal("H",dict(x,prognose=a["punkte"]),x["modell"])
        if neu["ev"]>0:
            yield neu
    z = a.get("korrektur")
    if z and q>=1.7 and "B" in strategien_bc(q,round(q*z["wert"]-100,4),z,m):
        neu = signal("I",dict(x,analyse=z),z["wert"])
        if neu["ev"]>0:
            yield neu


MODELLE = ("Basis","Minuten","Streuung","Minuten + Streuung","Spielverlauf",
           "Offensive","Kombiniert","Spielertyp","Deckung","Stil + Deckung")
START_CENT = (23774,24689,22339,24264,23274,23489,23489,24619,20715,22674)


def modellwahl(heat,plan,datum):
    """Je vier Signaltage einfrieren. Dezember als Starttraining, nie als Live-Gewinn."""
    tage = sorted(d for d in plan if d<datum)
    if len(tage)%4:
        return plan[tage[-1]]
    saldo = list(START_CENT)
    for i in range(10):
        for x in heat[str(i)].values():
            if x.get("wert") is None or nba_fehler.tag(x).isoformat()>=datum:
                continue
            delta = x["wert"]-x["linie"]
            if delta:
                saldo[i] += round(500*x["quote"])-500 if (delta>0)==(x["markt"]=="Über") else -500
    return str(max(range(10),key=saldo.__getitem__))


def stil_tipps(t,x,kandidaten):
    stil = (t.get("duellTest") or {}).get("stil")
    a = t.get("minutenTest")
    if not stil or not a or not a.get("verlauf"):
        return
    q = x["quote"]
    ps = [x["modell"],*a["chancen"],*a["verlauf"]["chancen"],*stil["chancen"]]
    def signal(k,i,basis):
        return dict(basis,heat=k,modell=ps[i],ev=round(q*ps[i]-100,4),
                    variante=MODELLE[i],modellNr=i,stilDelta=stil["delta"][0],
                    basisChance=basis["modell"])
    for y in kandidaten:
        if y["heat"]=="D" and q>=1.5:
            neu = signal("N",9,y)
            if neu["ev"]>0:
                yield neu
    if stil["delta"][0]>-.25 or q>3.15:
        return
    for i,p in enumerate(ps):
        neu = signal(str(i),i,x)
        if i==8:
            if q<1.7 or neu["ev"]<30 or x["marge"]>8:
                continue
        elif q<1.8 or neu["ev"]<(15 if i in (7,9) else 20):
            continue
        if i==7:
            if p-x["marktwert"]<10:
                continue
            yield dict(neu,heat="M")
        yield neu


def mehrfach_wahl(training, datum, robust=False):
    """Dezember 2026 als Starttraining. Je Linie jede Teilkombination einmal."""
    import json
    from pathlib import Path
    from itertools import combinations
    from collections import defaultdict
    daten = json.loads((Path(__file__).parent/"data/mehrfach-start.json").read_text("utf8"))
    for x in training.values():
        if x.get("wert") is None or nba_fehler.tag(x).isoformat()>=datum:
            continue
        diff = x["wert"]-x["linie"]
        if diff:
            hit = (diff>0)==(x["markt"]=="Über")
            daten.append((sorted(x["signale"]),round(500*x["quote"])*hit-500,nba_fehler.tag(x).isoformat()))
    bilanz = defaultdict(lambda:[0,0])
    tage = defaultdict(lambda:defaultdict(int))
    for codes,netto,tag in daten:
        if robust and tag>=datum:
            continue
        for n in range(3 if robust else 2,len(codes)+1):
            for regel in combinations(codes,n):
                b = bilanz[regel]
                b[0] += netto
                b[1] += 1
                if robust:
                    tage[regel][tag] += netto
    if robust:
        kandidaten = [(g-max(tage[k].values()),n,-len(k),k)
                      for k,(g,n) in bilanz.items() if n>=50 and g>max(tage[k].values())]
        return list(max(kandidaten)[3]) if kandidaten else []
    return list(max((g,n,-len(k),k) for k,(g,n) in bilanz.items() if n>=30)[3])


def mehrfach_sichern(h,neu,offen,jetzt):
    plan = h.setdefault("multiPlan",{})
    plan_d = h.setdefault("multiPlanD",{})
    training = h.setdefault("multiTraining",{})
    anders = False
    for datum in sorted({nba_fehler.tag(t).isoformat() for t in offen.values()}):
        if datum not in plan_d:
            frueher = sorted(d for d in plan_d if d<datum)
            plan_d[datum] = (plan_d[frueher[-1]] if len(frueher)%4 else mehrfach_wahl(training,datum,True))
            anders = True
        if datum not in plan:
            vorher = sorted(d for d in plan if d<datum)
            plan[datum] = (plan[vorher[-1]] if len(vorher)%4 else mehrfach_wahl(training,datum))
            anders = True
    for key,x in neu.items():
        codes = x["signale"].keys()-{"heatL"}
        if len(codes)<2:
            continue
        if key not in training:
            training[key] = dict(x,signale={k:x["signale"][k] for k in sorted(codes)})
            anders = True
        regeln = {"A":["valueB","heatI"],"B":["heatG","heatJ","heatN"],
                  "C":plan[nba_fehler.tag(x).isoformat()],
                  "D":plan_d[nba_fehler.tag(x).isoformat()]}
        for k,regel in regeln.items():
            gruppe = h.setdefault("multi"+k,{})
            if regel and codes.issuperset(regel) and key not in gruppe:
                gruppe[key] = dict(x,mehrfach=regel)
                anders = True
    return anders
