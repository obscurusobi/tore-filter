"""Zusatzmodell mit früheren Wurfzonen und defensiven Zuordnungen."""
import csv
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import defaultdict
from io import StringIO
from statistics import NormalDist


def laden(logs, duelle):
    spiele = {(x["game_id"], x["team_id"]): (x["game_date"], x["team_abbreviation"])
              for x in csv.DictReader(StringIO(logs))}
    daten = defaultdict(lambda: defaultdict(list))
    for x in csv.DictReader(StringIO(duelle)):
        spiel = spiele.get((x["game_id"], x["def_team_id"]))
        sek = float(x["matchup_minutes_sort"] or 0)
        if not spiel or sek <= 0:
            continue
        tag, team = spiel
        daten[tag][team].append([x["off_person_id"], x["def_person_id"], x["off_position"], sek,
                                 int(x["matchup_field_goals_attempted"]), int(x["matchup_field_goals_made"]),
                                 int(x["player_points"])])
    return dict(daten)


def summe(rows):
    return [sum(col) for col in zip(*rows)] if rows else [0]*12


class Profil:
    def __init__(self, basis, duelle, tag):
        self.angriff = defaultdict(list)
        self.abwehr = defaultdict(list)
        self.duelle = defaultdict(list)
        self.position = {}
        for datum in sorted(k for k in basis if k<tag):
            for team, gegner, personen, *_ in basis[datum]:
                z = []
                for pid,r in personen.items():
                    if r[5] is not None:
                        self.angriff[pid].append(r[5])
                        z.append(r[5])
                if z:
                    self.abwehr[gegner].append(summe(z))
        self.liga = summe([r for team in self.abwehr.values() for r in team[-20:]])
        for datum in sorted(k for k in duelle if k<tag):
            for team,rows in duelle[datum].items():
                self.duelle[team].append(rows)
                for pid,_,pos,*_ in rows:
                    if pos:
                        self.position[pid]=pos

        self.stile = {}
        for i, spiele in self.angriff.items():
            r = summe(spiele[-20:])
            n = sum(r[:6])
            if n>=30:
                self.stile[i] = ([x/n for x in r[:6]],sum(r[6:])/n,n/min(20,len(spiele)))
        self.cache = {}

    def stil(self, t, aus=()):
        """Ähnliche Wurfprofile und erwartete Verteidigeranteile vor Spielbeginn."""
        m, pid = t["matchup"], t["id"]
        team = m["gegner"]
        key = pid,team,frozenset(aus),m["wuerfe"]
        if pid not in self.stile or not self.duelle[team]:
            return
        if key not in self.cache:
            ziel,_,vol = self.stile[pid]
            dist = {i:sum(abs(x-y) for x,y in zip(ziel,z))+.3*abs(v-vol)/max(vol,v)
                    for i,(z,_,v) in self.stile.items() if i!=pid}
            nah = set(sorted(dist,key=dist.get)[:50])
            werte = defaultdict(lambda:[0,0,0,0])
            wurf = fehler = 0
            gesehen = set()
            for j,rows in enumerate(reversed(self.duelle[team][-20:])):
                for ang,k,pos,sek,fga,fgm,_ in rows:
                    if ang not in self.stile:
                        continue
                    delta = fgm-fga*self.stile[ang][1]
                    if ang in nah and fga:
                        wurf += fga
                        fehler += delta
                        gesehen.add(ang)
                    r = werte[k]
                    r[0] += sek*.88**j*(1+5*(ang in nah)+20*(ang==pid))
                    r[1] += delta
                    r[2] += fga
                    r[3] += sek*(j<5)
            pool = {k:r for k,r in werte.items() if r[3]>0}
            aktiv = {k:r for k,r in pool.items() if k not in aus}
            if not aktiv or wurf<30 or len(gesehen)<3:
                return
            def abwehr(gruppe):
                return sum(w*d/(n+80) for w,d,n,_ in gruppe.values())/sum(r[0] for r in gruppe.values())
            faktor = m["wuerfe"]*(2+sum(ziel[3:]))
            typ = faktor*fehler/(wurf+100)
            deckung = faktor*abwehr(aktiv)
            art = max(zip([sum(ziel[:2]),ziel[2],sum(ziel[3:])],
                          ["Korbnähe","Mitteldistanz","Dreier"]))[1]
            self.cache[key] = dict(art=art,n=len(gesehen),wurf=wurf,
                fehlt=sorted(pool.keys()-aktiv.keys()),effekt=deckung-faktor*abwehr(pool),
                haupt=max(aktiv,key=lambda k:aktiv[k][0]),delta=[typ,deckung,(typ+deckung)/2])
        a = self.cache[key]
        return dict(a,chancen=[round(prognose(t,a,x),3) for x in a["delta"]])

    def analyse(self, pid, team, m, aus=()):
        a=summe(self.angriff[pid][-20:])
        g=summe(self.abwehr[team][-20:])
        n=sum(a[:6])
        if n<30 or len(self.abwehr[team])<5 or not all(self.liga[:6]):
            return
        zonen=[]
        delta=0
        for i in range(6):
            liga=self.liga[i+6]/self.liga[i]
            w=m["wuerfe"]*a[i]/n
            delta+=w*(2 if i<3 else 3)*(g[i+6]-liga*g[i])/(g[i]+100)
            zonen.append([a[i],a[i+6],g[i],g[i+6],liga,w])
        out=dict(zonen=zonen,spiele=min(20,len(self.abwehr[team])),zone=delta,duell=0)
        position=self.position.get(pid,(m.get("position") or "")[-1:])
        stats=defaultdict(lambda:[0]*6)
        for j,rows in enumerate(reversed(self.duelle[team][-20:])):
            for ang,defid,pos,sek,fga,fgm,pkt in rows:
                r=stats[defid]
                r[0]+=sek*(1+4*bool(pos and pos==position)+35*(ang==pid))*.90**j
                r[1]+=fga
                r[2]+=fgm
                r[3]+=sek*(ang==pid)
                r[4]+=pkt*(ang==pid)
                r[5]+=sek*(j<5)
        kandidaten=[k for k,r in stats.items() if k not in aus and r[5]>0]
        if not kandidaten:
            return out
        k=max(kandidaten,key=lambda k:stats[k][0])
        score,versuche,treffer,sek,pkt,_=stats[k]
        teamquote=sum(g[6:])/sum(g[:6])
        anteil=min(.55,score/sum(stats[j][0] for j in kandidaten))
        out.update(id=k,versuche=versuche,treffer=treffer,sek=sek,pkt=pkt,
                   duell=anteil*m["wuerfe"]*2.2*(treffer-teamquote*versuche)/(versuche+100))
        return out


def prognose(t, a, delta):
    m=t["matchup"]
    vor=m["punkte"]
    sign=1 if t["markt"]=="Über" else -1
    anteil=m["anteil"]/100
    z=NormalDist().inv_cdf(anteil) if 0<anteil<1 else 0
    sigma=max(4,sign*(vor-t["linie"])/z) if z else 6
    f=NormalDist().cdf
    return max(0,min(100,m["wert"]+40*(f(sign*(vor+delta-t["linie"])/sigma)-f(sign*(vor-t["linie"])/sigma))))


def aktualisieren(h, jetzt):
    profile = {}
    aus = {k for k,v in h.get("einsatz",{}).get("status",{}).items() if v and v[0]=="aus"}
    for t in h.get("tipps",[]):
        start = datetime.fromisoformat(t["zeit"])
        if start<=jetzt:
            continue
        t.pop("duellTest",None)
        m = t.get("matchup") or {}
        if t.get("markt")=="DD" or not all(k in m for k in ("anteil","wuerfe","gegner","punkte","wert")):
            continue
        tag = start.astimezone(ZoneInfo("America/New_York")).date().isoformat()
        if tag not in profile:
            profile[tag]=Profil(h.get("wurfBasis",{}),h.get("duellBasis",{}),tag)
        a=profile[tag].analyse(t["id"],m["gegner"],m,aus)
        if a:
            a["chancen"]=[round(prognose(t,a,x),2) for x in (a["zone"],a["duell"],a["zone"]+a["duell"])]
            a["stil"]=profile[tag].stil(t,aus)
            t["duellTest"]=a
