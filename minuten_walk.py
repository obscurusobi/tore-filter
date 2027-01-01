"""Walk-Forward für Über-Punkte. Aufruf mit Spielerlog und Wechsel-CSV."""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from nba_minuten import laden, prognose, tag, historie


def lese(name):
    return json.loads(Path("data",name+".json").read_text("utf8"))


def lauf(daten):
    tipps = lese("nba")["tipps"] + lese("nba-ruecktest")
    for s in lese("dunk")["spiele"].values():
        tipps.extend(s)
    def vor(t, zeit):
        return zeit and datetime.fromisoformat(zeit)<datetime.fromisoformat(t["zeit"])
    tipps = [t for t in tipps if t["markt"]!="DD" and t.get("wert") is not None
             and not t.get("alt") and vor(t,t.get("stand"))
             and vor(t,t.get("prognoseStand") or t["stand"]) and t.get("matchup")]
    archiv = historie(tipps)
    from nba_duell import Profil
    h = lese("nba")
    profile = {}
    tage = {}
    for t in tipps:
        if t["markt"]!="Über":
            continue
        a = prognose(t,daten,archiv)
        if not a or not a["verlauf"]:
            continue
        angebote = [(q,b) for b,q in t["kurse"].items() if q>1 and
                    vor(t,t.get("erfasst",{}).get(b,t["stand"]))]
        if not angebote:
            continue
        q,b = max(angebote)
        m = t["matchup"]
        datum = tag(t).isoformat()
        if datum not in profile:
            profile[datum] = Profil(h["wurfBasis"],h["duellBasis"],datum)
        stil = profile[datum].stil(t)
        if not stil:
            continue
        a["stil"] = stil
        key = t["id"],t["linie"]
        tagliste = tage.setdefault(tag(t),{})
        assert key not in tagliste
        tagliste[key] = (t,q,b,[m["wert"],*a["chancen"],*a["verlauf"]["chancen"],*stil["chancen"]],a)
    namen = ["Bisher","Minuten","Streuung","Beides","Spielverlauf","Offensive","Kombiniert","Spielertyp","Deckung","Stil + Deckung"]
    # Vor jedem Block die EV-Schwelle je Modell aus ?lteren Tagen w?hlen.
    def schwelle(j, vorher):
        beste = {}
        for d in vorher:
            for (pid,l),(t,q,b,ps,a) in tage[d].items():
                ev = ps[j]*q-100
                if ev>beste.get((d,pid),(0,))[0]:
                    beste[d,pid] = ev, round(5*(q*(t["wert"]>l)-1),2)
        kandidaten = []
        for grenze in (0,5,10,15,20,25,30,40):
            netto = [g for ev,g in beste.values() if ev>grenze]
            if len(netto)>=30:
                kandidaten.append((round(sum(netto),2),-grenze))
        return -max(kandidaten)[1] if kandidaten else None

    ergebnisse = []
    auswahl = []
    for i in range(10,len(tage),4):
        test = sorted(tage)[i:i+4]
        for j,name in enumerate(namen):
            fehler, minuten, brier, wetten = {}, {}, [], {}
            for d in test:
                for (pid,l),(t,q,b,ps,a) in tage[d].items():
                    key = d,pid
                    m = a if j in (1,3) else t["matchup"]
                    if j>=7:
                        m = dict(m,punkte=m["punkte"]+a["stil"]["delta"][j-7])
                    elif j>=4:
                        v = a["verlauf"]
                        m = dict(punkte=v["punkte"][j-4], minuten=a["minuten"] if j==5 else v["minuten"])
                    fehler[key] = abs(m["punkte"]-t["wert"])
                    for datum,_,team in daten[t["team"]]:
                        if datum==str(d) and pid in team:
                            minuten[key] = abs(m["minuten"]-team[pid][0])
                    hit = int(t["wert"]>l)
                    p = ps[j]
                    brier.append((p/100-hit)**2)
                    ev = p*q-100
                    if ev>0 and ev>wetten.get(key,[0])[0]:
                        wetten[key] = [ev,d,name,t["name"],l,p,b,q,t["wert"],hit,round(5*(q*hit-1),2)]
            grenze = schwelle(j,sorted(tage)[:i])
            gefiltert = [w for w in wetten.values() if grenze is not None and w[0]>grenze]
            auswahl.extend(w+[grenze,w in gefiltert] for w in wetten.values())
            ergebnisse.append([i,test[0],test[-1],name,len(fehler),sum(fehler.values()),
                               len(minuten),sum(minuten.values()),len(brier),sum(brier),
                               len(wetten),sum(w[-2] for w in wetten.values()),
                               round(sum(w[-1] for w in wetten.values()),2),grenze,len(gefiltert),sum(w[-2] for w in gefiltert),round(sum(w[-1] for w in gefiltert),2)])
    print(len(tage),min(tage),max(tage))
    for name in namen:
        rows = [r for r in ergebnisse if r[3]==name]
        def total(i):
            return sum(r[i] for r in rows)
        print(name,total(4),total(5)/total(4),total(6),total(7)/total(6),total(9)/total(8),
              total(10),total(11),total(12),total(14),total(15),total(16),[r[13] for r in rows])
    return ergebnisse,auswahl


if __name__=="__main__":
    daten = laden(*(Path(p).read_text("utf-8-sig") for p in sys.argv[1:3]))
    blocks, bets = lauf(daten)
    for name,rows,header in [
        ("Bloecke",blocks,"Vorlauftage Von Bis Modell Spieler SummePunktefehler Minutenfälle SummeMinutenfehler Linien BrierSumme Wetten Treffer Gewinn EVGrenze Auswahl Siege Netto"),
        ("Wetten",bets,"EV Datum Modell Spieler Linie Chance Buch Quote Punkte Treffer Gewinn EVGrenze Auswahl")]:
        with open("Stil-"+name+".csv","w",encoding="utf-8-sig",newline="") as f:
            w = csv.writer(f,delimiter=";")
            w.writerow(header.split())
            w.writerows(rows)
