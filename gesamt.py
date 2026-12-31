"""Experimentelles NBA-Teammodell für Spielpunkte einschließlich Verlängerung."""
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean, pstdev, NormalDist
from zoneinfo import ZoneInfo
import nba_de
import json

OST = ZoneInfo("America/New_York")


def teamform(daten):
    gruppen = defaultdict(list)
    for (pid, tag), r in daten.items():
        if len(r) >= 17 and r[8] > 0:
            gruppen[tag, r[1], r[2]].append((pid,r))
    teams = defaultdict(list)
    for (tag, team, gegner), a in gruppen.items():
        b = gruppen.get((tag, gegner, team), [])
        minuten = [sum(r[8] for _,r in g) for g in (a,b)]
        if min(minuten) < 230 or abs(minuten[0]-minuten[1]) > 10:
            continue
        def summe(i):
            return sum(r[i] for _,r in a)
        besitz = sum(r[9]+.44*r[11]-r[12]+r[13] for _,r in a+b)/2
        if not 70 < besitz < 160:
            continue
        punkte, gegen = summe(3), sum(r[3] for _,r in b)
        teams[team].append(dict(tag=tag,gegner=gegner,p=punkte,g=gegen,
            heim=a[0][1][17] if len(a[0][1])>17 else None,
            tempo=besitz*240/mean(minuten),angriff=100*punkte/besitz,abwehr=100*gegen/besitz,
            versuche=summe(9),treffer3=summe(15),trefferFrei=summe(16),
            dreier=summe(10),frei=summe(11),verlust=summe(13),offreb=summe(12),
            wurf=100*(punkte-summe(16))/max(2*summe(9),1),
            spieler={pid:r[3] for pid,r in a}))
    return {k:sorted(v,key=lambda x:x["tag"],reverse=True)[:30] for k,v in teams.items()}


def prognose(form,spiel,spieler,status):
    tag = datetime.fromisoformat(spiel["zeit"]).astimezone(OST).date()
    vor = {k:[r for r in v if r["tag"]<str(tag)][:20] for k,v in form.items()}
    liga = [r for v in vor.values() for r in v]
    if len(liga)<150 or any(len(vor.get(k,[]))<8 for k in spiel["teams"]):
        return None
    mittel = {k:mean(r[k] for r in liga) for k in ("angriff","abwehr","tempo")}
    def profil(team,heim):
        a = vor[team]
        ort = [r for r in a if r["heim"] is heim]
        def wert(k):
            # Die letzten fünf und passende Heim-/Auswärtsspiele stärker gewichten.
            return (sum(r[k] for r in a+a[:5]+ort)+6*mittel[k])/(len(a)+5+len(ort)+6)
        aus, fraglich, minus = [], [], 0
        for pid,m in status.items():
            p = spieler.get(pid)
            if not p or p["team"]!=team:
                continue
            beitrag = mean(r["spieler"].get(pid,0) for r in a)
            if beitrag < 5:
                continue
            if m[0]=="aus":
                aus.append(p["name"])
                minus += max(0,beitrag-5)*.18
            elif m[0]=="fraglich":
                fraglich.append(p["name"])
        pause = (tag-datetime.fromisoformat(a[0]["tag"]).date()).days-1
        return dict(team=team,n=len(a),ort=len(ort),pause=pause,aus=aus,fraglich=fraglich,
            korrektur=-min(6,minus)-(1 if pause==0 else 0),
            **{k:wert(k) for k in mittel},
            **{k:mean(r[k] for r in a) for k in ("p","g","dreier","frei","verlust","offreb","wurf")},
            letzte=[(r["tag"],r["gegner"],r["p"],r["g"]) for r in a[:5]])
    a,b = [profil(k,i==0) for i,k in enumerate(spiel["teams"])]
    # Durchschnittliche zusätzliche Spielzeit der Liga inklusive Verlängerungen.
    tempo = (a["tempo"]+b["tempo"])/2
    faktor = mean(r["p"] for r in liga)*100/(mittel["tempo"]*mittel["angriff"])
    for x,y in ((a,b),(b,a)):
        x["punkte"] = tempo*faktor*(x["angriff"]+y["abwehr"]-mittel["angriff"])/100+x["korrektur"]
    mu = a["punkte"]+b["punkte"]
    werte = [r["p"]+r["g"] for k in spiel["teams"] for r in vor[k]]
    sigma = max(10, .5*pstdev(werte)+.5*pstdev(r["p"]+r["g"] for r in liga))
    modell = NormalDist(mu,sigma)
    for l in spiel["linien"]:
        grenze = l["linie"]
        rand = .5 if float(grenze).is_integer() else 0
        l["unter"] = 100*modell.cdf(grenze-rand)
        l["ueber"] = 100*(1-modell.cdf(grenze+rand))
    varianten(vor,liga,spiel,spieler,status,mittel,faktor,sigma)
    return dict(teams=[a,b],wert=mu,tempo=tempo,streuung=sigma)


def angebote(event):
    linien = defaultdict(list)
    for b in event.get("bookmakers",[]):
        for m in b["markets"]:
            if m["key"]!="totals":
                continue
            paare = defaultdict(dict)
            for o in m["outcomes"]:
                if o.get("point") and (o.get("price") or 0)>1:
                    paare[o["point"]][o["name"]]=o["price"]
            for grenze,p in paare.items():
                if "Over" in p and "Under" in p:
                    linien[grenze].append([b["title"],p["Over"],p["Under"]])
    return sorted([dict(linie=k,kurse=v) for k,v in linien.items()],key=lambda x:(-len(x["kurse"]),x["linie"]))


def laden(h,jetzt,nba):
    alt = h.setdefault("gesamt",{})
    h["gesamtHinweis"] = ""
    if h.get("rest",0)<1:
        h["gesamtHinweis"]="Quotenkontingent aufgebraucht."
        return
    try:
        events = nba.api(h, "/odds", bookmakers=nba.ANBIETER, markets="totals", oddsFormat="decimal")
        for e in events:
            start=datetime.fromisoformat(e["commence_time"])
            if not jetzt<start<=jetzt+timedelta(hours=36):
                continue
            teams=[nba.TEAMS.get(e[k].split()[-1]) for k in ("home_team","away_team")]
            if all(teams):
                nba_de.deutsch(e)
                extra=[b for b in h.get("deGesamt",{}).get(e["id"],[]) if b["markets"]]
                e["bookmakers"]=extra+[b for b in e["bookmakers"] if b["title"] not in {a["title"] for a in extra}]
                alt[e["id"]]=dict(teams=teams,zeit=e["commence_time"],stand=jetzt.isoformat(),linien=angebote(e))
    except Exception as exc:
        h["gesamtHinweis"]="Gesamtquoten konnten nicht aktualisiert werden."
        print("Gesamtquoten",type(exc).__name__)
    # Spielplan auch dann anzeigen, wenn noch keine Linie angeboten wird.
    for tag in (nba.spieltag(jetzt),nba.spieltag(jetzt)+timedelta(days=1)):
        try:
            url="https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates="
            for e in json.loads(nba.abruf(url+tag.strftime("%Y%m%d")))["events"]:
                start=datetime.fromisoformat(e["date"])
                if not jetzt<start<=jetzt+timedelta(hours=36):
                    continue
                seiten={t["homeAway"]:nba.TEAMS.get(t["team"]["displayName"].split()[-1]) for t in e["competitions"][0]["competitors"]}
                teams=[seiten["home"],seiten["away"]]
                if all(teams) and not any(s["teams"]==teams and abs(datetime.fromisoformat(s["zeit"])-start)<timedelta(hours=4) for s in alt.values()):
                    alt["espn"+e["id"]]=dict(teams=teams,zeit=e["date"],linien=[])
        except Exception as exc:
            print("Spielplan Gesamtpunkte",type(exc).__name__)
    for key,s in list(alt.items()):
        if key.startswith("espn") and any(not k.startswith("espn") and v["teams"]==s["teams"] and
                abs(datetime.fromisoformat(v["zeit"])-datetime.fromisoformat(s["zeit"]))<timedelta(hours=4) for k,v in alt.items()):
            del alt[key]


def rechnen(h,jetzt):
    for s in h.get("gesamt",{}).values():
        if datetime.fromisoformat(s["zeit"])>jetzt:
            s["modell"]=prognose(h.get("teamform",{}),s,h["spieler"],h.get("einsatz",{}).get("status",{}))
            s["berechnet"]=jetzt.isoformat()


def varianten(vor, liga, spiel, spieler, status, mittel, faktor, sigma):
    """Feste Varianten. Keine Anpassung der Gewichte anhand der Testresultate."""
    rating = {team:{k:mean(r[k] for r in reihe) for k in ("angriff","abwehr")}
              for team,reihe in vor.items() if reihe}
    def bereinigt(r,k):
        gegenseite = "abwehr" if k=="angriff" else "angriff"
        gegner = rating.get(r["gegner"],mittel)
        return r[k]-.6*(gegner[gegenseite]-mittel[gegenseite])

    def wurfprofil(rows):
        rows=[r for r in rows if "versuche" in r]
        if len(rows)<5:
            return None
        def total(k):
            return sum(r[k] for r in rows)
        drei=total("dreier")
        zwei=total("versuche")-drei
        if min(drei,zwei)<=0:
            return None
        return (drei/(zwei+drei),total("treffer3")/drei,
                (total("p")-total("trefferFrei")-3*total("treffer3"))/(2*zwei))

    standard=wurfprofil(liga)
    paare={(r["tag"],k):r for k,reihe in vor.items() for r in reihe}
    def team(k,heim,extra):
        a=vor[k]
        gewichtet=a+a[:5]*extra+[r for r in a if r["heim"] is heim]
        def rate(key):
            return (sum(bereinigt(r,key) for r in gewichtet)+10*mittel[key])/(len(gewichtet)+10)
        tempo=(sum(r["tempo"] for r in gewichtet)+10*mittel["tempo"])/(len(gewichtet)+10)
        abzug=0
        for pid,m in status.items():
            if m[0]!="aus" or spieler.get(pid,{}).get("team")!=k:
                continue
            mit=[r for r in a if pid in r["spieler"]]
            beitrag=mean(r["spieler"].get(pid,0) for r in a)
            if beitrag<5 or len(mit)<3:
                continue
            ohne=[r for r in a if pid not in r["spieler"] and r["tag"]>=mit[-1]["tag"]]
            basis=-.18*(beitrag-5)
            if ohne:
                delta=mean(bereinigt(r,"angriff") for r in ohne)-mean(bereinigt(r,"angriff") for r in mit)
                gewicht=min(len(mit),len(ohne))
                basis=(8*basis+gewicht*max(-10,min(10,delta)))/(8+gewicht)
            abzug+=basis
        gegner=[paare[r["tag"],r["gegner"]] for r in gewichtet if (r["tag"],r["gegner"]) in paare]
        return dict(tempo=tempo,off=rate("angriff"),defensiv=rate("abwehr"),
                    wurf=wurfprofil(gewichtet),zugelassen=wurfprofil(gegner),
                    korrektur=max(-7,min(3,abzug))-(1 if a[0]["tag"]==gestern else 0))

    def punkte(x,y,tempo):
        rating=x["off"]+y["defensiv"]-mittel["angriff"]
        if standard and x["wurf"] and y["zugelassen"]:
            # Eigene Wurfverteilung und vom Gegner zugelassene Trefferquoten.
            anteil,drei,zwei=[.45*u+.35*v+.20*w for u,v,w in zip(x["wurf"],y["zugelassen"],standard)]
            def effizienz(a,d,z):
                return 3*a*d+2*(1-a)*z
            signal=mittel["angriff"]+88*(effizienz(anteil,drei,zwei)-effizienz(*standard))
            rating=.75*rating+.25*signal
        return tempo*faktor*rating/100+x["korrektur"]

    gestern=str(datetime.fromisoformat(spiel["zeit"]).astimezone(OST).date()-timedelta(days=1))
    werte={}
    for name,extra in (("team",0),("form",2)):
        a,b=[team(k,i==0,extra) for i,k in enumerate(spiel["teams"])]
        tempo=(a["tempo"]+b["tempo"])/2
        werte[name]=punkte(a,b,tempo)+punkte(b,a,tempo)
    for l in spiel["linien"]:
        grenze=l["linie"]
        rand=.5 if float(grenze).is_integer() else 0
        l["varianten"]={}
        for name,mu in dict(werte,markt=.75*grenze+.25*werte["team"]).items():
            dist=NormalDist(mu,sigma)
            l["varianten"][name]=dict(modell=round(mu,3),chancen=[
                round(100*(1-dist.cdf(grenze+rand)),5),round(100*dist.cdf(grenze-rand),5)])
    return werte


def strategie_tipp(spiel,bericht):
    """Tipico und Winamax zuerst, dann weitere deutsche Angebote."""
    namenfolge=list(nba_de.OP.values())+list(nba_de.DE.values())+["DraftKings"]
    anbieter=next((name for name in namenfolge if any(k[0]==name for l in spiel["linien"] for k in l["kurse"])),None)
    for l in spiel["linien"]:
        paar=next((k for k in l["kurse"] if k[0]==anbieter),None)
        if not paar or not l.get("varianten"):
            continue
        form=l["varianten"]["form"]
        p=form["chancen"]
        ew=[p[i]*paar[i+1]-sum(p) for i in range(2)]
        i=0 if ew[0]>=ew[1] else 1
        if ew[i]<=0:
            return None
        quote=paar[i+1]
        namen=[]
        if bericht and 1.85<=quote<1.90:
            namen.append("A")
        if i==1 and round(l["linie"]-form["modell"],3)>=10:
            namen.append("B")
        if namen:
            return dict(buch=paar[0],namen=namen,teams=spiel["teams"],zeit=spiel["zeit"],stand=spiel["stand"],
                        berechnet=spiel["berechnet"],linie=l["linie"],quote=quote,i=i,
                        chance=p[i],modell=form["modell"],bericht=bericht)
        return None


def strategie_ergebnisse(archiv,jetzt,nba):
    offen=defaultdict(list)
    for t in archiv.values():
        start=datetime.fromisoformat(t["zeit"])
        if "punkte" not in t and start+timedelta(hours=2)<=jetzt<start+timedelta(days=14):
            offen[start.astimezone(OST).date()].append(t)
    for tag,tipps in offen.items():
        try:
            url="https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates="
            for e in json.loads(nba.abruf(url+tag.strftime("%Y%m%d")))["events"]:
                if e["status"]["type"]["name"]!="STATUS_FINAL":
                    continue
                seiten=sorted(e["competitions"][0]["competitors"],key=lambda x:x["homeAway"]!="home")
                teams=[nba.TEAMS.get(x["team"]["displayName"].split()[-1]) for x in seiten]
                for t in tipps:
                    if teams==t["teams"] and abs(datetime.fromisoformat(e["date"])-datetime.fromisoformat(t["zeit"]))<timedelta(hours=4):
                        t["punkte"]=[int(x["score"]) for x in seiten]
        except Exception as exc:
            print("Ergebnisse der Gesamtstrategien",type(exc).__name__)


def strategien(h,jetzt,nba):
    archiv=h.setdefault("strategien",{})
    bericht=h.get("einsatz",{})
    strategie_ergebnisse(archiv,jetzt,nba)
    for sid,s in h.get("gesamt",{}).items():
        start=datetime.fromisoformat(s["zeit"])
        if start<=jetzt or not s.get("modell") or not s.get("stand"):
            continue
        if sid in archiv and datetime.fromisoformat(archiv[sid]["zeit"])<=jetzt:
            continue
        abgedeckt=(bericht.get("stand") and all(k in bericht.get("abdeckung",[]) for k in s["teams"])
                   and datetime.fromisoformat(bericht["stand"]).astimezone(OST).date()==start.astimezone(OST).date())
        t=strategie_tipp(s,bericht.get("stand") if abgedeckt else None)
        if t:
            archiv[sid]=t
        else:
            archiv.pop(sid,None)
