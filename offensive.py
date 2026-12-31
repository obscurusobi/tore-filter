"""Zusätzliche Prognosen für Punkte bei Ausfällen, ohne Zugriff auf Ergebnisse."""
from math import floor
from random import Random
from statistics import NormalDist, pstdev

LAEUFE = 10000


def begrenze(x, a, b):
    return min(b, max(a, x))


def rolle(p, m, teamwuerfe):
    r = p["rotation"]
    mit, ohne = p["mit"], p["ohne"]
    if not min(teamwuerfe) or not mit[5] or not m["wuerfe"]:
        return
    anteile = [100*z[1]*z[0]/36/n for z, n in zip(r["phasen"], teamwuerfe)]
    n = min(mit[0], ohne[0])
    gewicht = n/(n+8)
    bank = min(teamwuerfe)/(min(teamwuerfe)+200)
    # Drei alternative Schätzungen derselben Wurfmenge, keine Addition der Effekte.
    basis = m["wuerfe"] + p["rolle"]/1.08
    tempo = m["tempo"]*m["minuten"]/36
    usage = mit[2]*tempo*begrenze(ohne[5]/mit[5], .6, 1.8)
    phase = anteile[1]/100*90*tempo*36/48
    verteilt = r["vorher"]+min(r["frei"],max(0,r["danach"]-r["vorher"]))
    if r["danach"] < r["vorher"]:
        verteilt = r["danach"]
    wurf = (basis + gewicht*(usage+verteilt*m["tempo"]) + bank*phase)/(1+2*gewicht+bank)
    drei = (m["dreier"]+gewicht*ohne[3]*tempo)/(1+gewicht)
    frei = (m["frei"]+gewicht*ohne[4]*tempo)/(1+gewicht)
    punkte = m["punkte"]+p["zusammen"]-p["rolle"]+1.08*(wurf-m["wuerfe"])+.78*(frei-m["frei"])
    r["offensive"] = dict(anteile=anteile, wuerfe=wurf, drei=min(wurf,drei), frei=frei, punkte=max(0,punkte))


def simulation(o, m, rows, seed, anzahl=LAEUFE):
    # Gemeinsame Spielprofile bewahren z.B. kurze Einsätze mit wenigen Würfen.
    rng = Random(seed)
    zufall = rng.random
    profile = [(r[8],r[9]-r[10],r[10],r[11]) for r in rows]
    mittel = [sum(x)/len(rows) for x in zip(*profile)]
    ziel = [o["wuerfe"]-o["drei"],o["drei"],o["frei"]]
    treffer = [sum((r[3]-3*r[15]-r[16])/2 for r in rows),sum(r[15] for r in rows),sum(r[16] for r in rows)]
    q = [(k+a)/(len(rows)*mu+b) for k,mu,a,b in zip(treffer,mittel[1:],(5.4,3.6,3.9),(10,10,5))]
    faktor = o["punkte"]/max(.01,sum(v*p*s for v,p,s in zip(ziel,q,(2,3,1))))
    q = [begrenze(p*faktor,0,1) for p in q]
    gewichte = []
    for minuten, *versuche in profile:
        zeit = begrenze(m["minuten"]+minuten-mittel[0],0,48)
        gewichte.append([(n+2)*zeit/(minuten+8) for n in versuche])
    skala = [v*len(rows)/max(.01,sum(spalte)) for v,spalte in zip(ziel,zip(*gewichte))]
    varianten = [[x*s for x,s in zip(g,skala)] for g in gewichte]
    werte = []
    for _ in range(anzahl):
        punkte = 0
        for v,p,s in zip(rng.choice(varianten),q,(2,3,1)):
            for _ in range(floor(v+zufall())):
                if zufall()<p:
                    punkte += s
        werte.append(punkte)
    return sorted(werte)


def prognose(t, p, tage, cache=None):
    o = p.get("rotation",{}).get("offensive")
    rows = tage[:20]
    if not o or len(rows)<10 or any(len(r)<17 for r in rows):
        return
    m = t["matchup"]
    # Mehrere Linien desselben Spielers teilen sich dieselben Szenarien.
    seed = t["spiel"]+"|"+t["id"]
    key = (seed,m["minuten"],o["punkte"],o["wuerfe"],o["drei"],o["frei"])
    if cache is None:
        cache = {}
    if key not in cache:
        cache[key] = simulation(o,m,rows,seed)
    werte = cache[key]
    sigma = max(4,pstdev(r[3] for r in rows))
    normal = NormalDist(o["punkte"],sigma).cdf(t["linie"])
    unter = sum(x<t["linie"] for x in werte)/len(werte)
    if t["markt"]=="Über":
        normal, unter = 1-normal, 1-unter
    volumen = wurfsicherheit(rows,m["minuten"],o["wuerfe"],o["punkte"],t["linie"],t["markt"],t["modell"]["wert"])
    return dict(**volumen,rolle=round(.6*t["modell"]["wert"]+40*normal,1), simulation=round(100*unter,1),
                mittel=round(sum(werte)/len(werte),2), band=[werte[1000],werte[8999]])


def wurfsicherheit(rows, minuten, ziel, punkte, linie, markt, basis):
    """Frühere Spielverläufe auf die erwartete Einsatzzeit übertragen."""
    from math import ceil
    n = len(rows)
    mittel = sum(r[8] for r in rows)/n
    rate = sum(r[9] for r in rows)/max(1,n*mittel)
    # Kurze Einsätze zum persönlichen Mittel glätten. Die neue Rolle
    # bleibt die Hauptprognose, die bisherige Rate erhält 25 % Gewicht.
    szenarien = []
    for r in rows:
        zeit = begrenze(minuten+r[8]-mittel,0,48)
        relativ = (r[9]+8*rate)/max(.01,(r[8]+8)*rate)
        szenarien.append(zeit*relativ)
    erwartung = .75*ziel+.25*rate*minuten
    faktor = erwartung*n/max(.01,sum(szenarien))
    w = [s*faktor for s in szenarien]
    grenze = ceil(.8*ziel)
    def chance(k):
        return round(100*(1+sum(x>=k-.5 for x in w))/(n+2),1)
    # Reststreuung der Punkte nach Abzug des Wurfvolumens.
    sigma = max(3,pstdev(r[3]-1.08*r[9] for r in rows))
    unten = sum(NormalDist(punkte+1.08*(x-ziel),sigma).cdf(linie) for x in w)/n
    anteil = 1-unten if markt=="Über" else unten
    return dict(mindestwurf=grenze, sicherheit=chance(grenze), voll=chance(ceil(ziel)),
                kombiniert=round(.6*basis+40*anteil,1))
