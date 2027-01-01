"""Zonen und Abschlussanteile für NBA-Punkte. Nur beendete frühere Spieltage."""
import csv
import rotation
import nba_tabelle
import nba_duell
import offensive
from collections import defaultdict
from datetime import datetime
from io import StringIO
from statistics import NormalDist, pstdev

from zoneinfo import ZoneInfo

OST = ZoneInfo("America/New_York")
QUELLE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"


def zone(x, y, wert):
    # NBA Legacy-Koordinaten in Zehntelfuß, Korb im Ursprung.
    if wert == 3:
        return (3 if x < 0 else 5) if abs(x) >= 220 and y <= 92 else 4
    if x*x + y*y <= 40**2:
        return 0
    return 1 if abs(x) <= 80 and y <= 138 else 2


def laden(log, wuerfe, wechsel='', orte=None, zugelassen=None):
    feldpunkte = defaultdict(list)
    positionen = defaultdict(list)
    zeiten = rotation.zeiten(wechsel)
    gruppen = defaultdict(dict)
    teams = defaultdict(list)
    for r in csv.DictReader(StringIO(log)):
        if float(r["min"] or 0) > 0:
            teams[r["game_id"], r["team_id"]].append(r)
    treffer = defaultdict(lambda: [0]*12)
    for r in csv.DictReader(StringIO(wuerfe)):
        if not r["x_legacy"] or not r["y_legacy"] or r["made"] not in ("true", "false"):
            continue
        if zeiten:
            rotation.wurf(gruppen, r)
        i = zone(float(r["x_legacy"]), float(r["y_legacy"]), int(r["shot_value"]))
        if orte is not None:
            positionen[r["game_id"], r["shooter_id"]].append([
                round(float(r["x_legacy"])), round(float(r["y_legacy"])), int(r["made"] == "true")])
        if zugelassen is not None and r["made"] == "true":
            feldpunkte[r["game_id"], r["shooter_id"]].append([
                round(float(r["x_legacy"])), round(float(r["y_legacy"])), int(r["shot_value"]), i])
        a = treffer[r["game_id"], r["shooter_id"]]
        a[i] += 1
        a[i+6] += int(r["made"] == "true")
    tage = defaultdict(list)
    for (spiel, teamid), kader in teams.items():
        minuten = sum(float(r["min"]) for r in kader)
        def nutzung(r):
            return int(r["fga"]) + 0.44*int(r["fta"]) + int(r["tov"])
        gesamt = sum(map(nutzung, kader))
        if minuten < 230 or not gesamt:
            continue
        # Unvollständige Wurfkarten nicht als schwache Offensive interpretieren.
        zonen = [treffer[spiel, r["player_id"]] for r in kader]
        korrekt = all(sum(z[:6]) == int(r["fga"]) and sum(z[6:]) == int(r["fgm"])
                      and sum(z[3:6]) == int(r["fg3a"]) for z, r in zip(zonen, kader))
        personen = {}
        for r, z in zip(kader, zonen):
            if korrekt and orte is not None:
                pid = r["player_id"]
                orte.setdefault(pid, []).append([r["game_date"], positionen[spiel, pid]])
            m = float(r["min"])
            usg = 100*nutzung(r)*minuten/(5*m*gesamt)
            personen[r["player_id"]] = [m, int(r["fga"]), int(r["fg3a"]), int(r["fta"]),
                                          round(usg, 2), z if korrekt else None]
        if korrekt and zugelassen is not None:
            gegner = r["matchup"].split()[-1]
            punkte = [wurf for pid in personen for wurf in feldpunkte[spiel, pid]]
            zugelassen.setdefault(gegner, []).append([r["game_date"], punkte])
        key = spiel, teamid
        phasen = rotation.pruefen(zeiten.get(key), gruppen.get(key), personen) if korrekt else []
        tage[r["game_date"]].append([r["team_abbreviation"], r["matchup"].split()[-1], personen, phasen])
    if orte is not None:
        for pid, spiele in orte.items():
            orte[pid] = sorted(spiele, reverse=True)[:20]
    if zugelassen is not None:
        for team, spiele in zugelassen.items():
            zugelassen[team] = sorted(spiele, reverse=True)[:20]
    return dict(tage)


def addiere(a, b):
    for i, x in enumerate(b):
        a[i] += x


class Saison:
    def __init__(self, daten):
        self.teams = defaultdict(dict)
        self.rest = iter(sorted(daten.items()))
        self.tag = next(self.rest, None)
        self.reihen = defaultdict(dict)
        self.abwehr = defaultdict(lambda: [0]*12)
        self.spiele = defaultdict(int)
        self.stand = ""

    def vor(self, tag):
        if self.stand >= tag:
            raise ValueError("Spieltage chronologisch auswerten")
        while self.tag and self.tag[0] < tag:
            datum, spiele = self.tag
            for team, gegner, personen, *extra in spiele:
                self.teams[team][datum] = (personen, extra[0] if extra else [])
                for pid, row in personen.items():
                    self.reihen[pid, team][datum] = row
                    if row[5] is not None:
                        addiere(self.abwehr[gegner], row[5])
                        addiere(self.abwehr["Liga"], row[5])
                if next(iter(personen.values()))[5] is not None:
                    self.spiele[gegner] += 1
                    self.spiele["Liga"] += 1
            self.stand = datum
            self.tag = next(self.rest, None)

    def profil(self, t, rollen, namen):
        m = t["matchup"]
        gegner = m["gegner"]
        reihe = self.reihen[t["id"], t["team"]]
        stars = t["modell"].get("stars") or []
        p = dict(stand=self.stand, zone=0, rolle=0)
        ohne = set()
        if stars and all(s in rollen for s in stars):
            def tage(art):
                return set(reihe).intersection(*({r[3] for r in rollen[s][art]} for s in stars))
            ohne, mit = tage("ohne"), tage("mit")
            if ohne and mit:
                a, b = rate([reihe[d] for d in sorted(mit)]), rate([reihe[d] for d in sorted(ohne)])
                p.update(mit=a, ohne=b, stars=[namen[s]["name"] for s in stars])
                # Saisonanteil je Minute ersetzt teilweise die bisherige 20-Spiele-Rate.
                # Minuten werden im Gegnerprofil bereits angepasst.
                gewicht = min(a[0], b[0])/(min(a[0], b[0])+6)
                fga, drei, frei = [x*m["minuten"]*m["tempo"]/36 for x in b[2:5]]
                p["rolle"] = round(gewicht*((fga-m["wuerfe"])*1.08 +
                    (drei-m["dreier"])*0.02 + (frei-m["frei"])*0.78), 3)
        spieler, ausfall = [0]*12, [0]*12
        for d, r in reihe.items():
            if r[5] is not None:
                addiere(spieler, r[5])
                if d in ohne:
                    addiere(ausfall, r[5])
        if sum(spieler[:6]) >= 30 and self.spiele[gegner] >= 5 and self.spiele["Liga"] >= 100:
            liga, abwehr = self.abwehr["Liga"], self.abwehr[gegner]
            p.update(wurf=spieler, ausfall=ausfall, gegner=abwehr, liga=liga,
                     n=self.spiele[gegner], nl=self.spiele["Liga"])
            p["zone"] = round(zoneneffekt(p, m, False), 3)
            p["zusammen"] = round(zoneneffekt(p, m, True) + p["rolle"], 3)
            if "mit" in p:
                rotation.berechnen(self.teams[t["team"]], t["id"], stars, mit, ohne, m, namen, p)
        return p


def rate(rows):
    minuten = sum(r[0] for r in rows)
    return [len(rows), round(minuten/len(rows), 2),
            *[round(sum(r[i] for r in rows)*36/minuten, 2) for i in (1, 2, 3)],
            round(sum(r[4]*r[0] for r in rows)/minuten, 2)]


def zoneneffekt(p, m, mit_ausfall):
    # Nur die Abweichung vom allgemeinen Zweier-/Dreierprofil einrechnen.
    s, o, g, l = (p[k] for k in ("wurf", "ausfall", "gegner", "liga"))
    delta = 0
    for start, wert, versuche in [(0, 2, m["wuerfe"]-m["dreier"]), (3, 3, m["dreier"])]:
        idx = range(start, start+3)
        def n(a):
            return sum(a[i] for i in idx)
        if not n(l) or not n(g):
            continue
        anteile, angepasst, quote, abweichung = [], [], [], []
        for i in idx:
            basis = l[i]/n(l)
            anteil = (s[i]+20*basis)/(n(s)+20)
            if mit_ausfall and n(o):
                anteil = (o[i]+60*anteil)/(n(o)+60)
            liga = l[i+6]/max(1, l[i])
            anteile.append(anteil)
            angepasst.append(anteil*(g[i]+500*basis)/(n(g)+500)/max(basis, 0.001))
            quote.append((s[i+6]+30*liga)/(s[i]+30))
            abweichung.append((g[i+6]-g[i]*liga)/(g[i]+150))
        mittel = sum(l[i]*x for i, x in zip(idx, abweichung))/n(l)
        if sum(angepasst):
            delta += wert*versuche*sum(b/sum(angepasst)*(q+x-mittel)-a*q
                for a, b, q, x in zip(anteile, angepasst, quote, abweichung))
    return delta


def prognosen(t, p, rows):
    m = t["matchup"]
    sigma = max(4, pstdev(r[3] for r in rows[:20]))
    def wert(delta):
        unten = NormalDist(m["punkte"]+delta, sigma).cdf(t["linie"])
        return round(0.6*t["modell"]["wert"]+40*(unten if t["markt"] == "Unter" else 1-unten), 1)
    werte = [m["wert"], wert(p["zone"]), wert(p["rolle"]), wert(p.get("zusammen", p["rolle"]))]
    return werte + [wert(x) for x in p.get("rotation", {}).get("punkte", [])]


def aktualisieren(h, jetzt, abruf):
    jahr = jetzt.year + (jetzt.month >= 10)
    if h.get("wurfAbruf") != jetzt.date().isoformat() or not h.get("rotationCache") or "tabSpiele" not in h or not h.get("wurfOrte") or not h.get("gegnerOrte") or not h.get("duellBasis"):
        try:
            try:
                wechsel = abruf(QUELLE + f"nba_game_stints/nba_game_stints_{jahr}.csv")
            except Exception as e:
                print("::warning::Wechselzeiten fehlen", type(e).__name__)
                wechsel = ""
            logs = abruf(QUELLE + f"nba_stats_player_game_logs/player_game_logs_{jahr}.csv")
            try:
                daten = nba_duell.laden(logs, abruf(QUELLE + f"nba_stats_game_matchups/game_matchups_{jahr}.csv"))
                if daten:
                    h.update(duellBasis=daten,duellJahr=jahr)
            except Exception as exc:
                print("::warning::Direkte Duelle fehlen", type(exc).__name__)
            if wechsel:
                import nba_minuten
                minuten = nba_minuten.laden(logs, wechsel)
                if minuten:
                    h["minutenBasis"] = minuten
            h["tabSpiele"] = nba_tabelle.ergebnisse(logs)
            h["tabJahr"] = jahr
            orte, zugelassen = {}, {}
            basis = laden(logs,
                          abruf(QUELLE + f"nba_shot_lineups/shot_lineups_{jahr}.csv"), wechsel, orte, zugelassen)
            if not any(row[5] for spiele in basis.values() for _, _, team, *_ in spiele for row in team.values()):
                raise ValueError("Keine vollständigen Wurfkarten")
            h.update(rotationCache=True, wurfOrte=orte, gegnerOrte=zugelassen, wurfBasis=basis, wurfAbruf=jetzt.date().isoformat(), wurfJahr=jahr)
        except Exception as e:
            print("::warning::Wurfkarten fehlen", type(e).__name__)
    saison = Saison(h.get("wurfBasis", {}) if h.get("wurfJahr") == jahr else {})
    karten, cache, tabellen = {}, {}, {}
    for t in sorted(h.get("tipps", []), key=lambda t: datetime.fromisoformat(t["zeit"])):
        start = datetime.fromisoformat(t["zeit"])
        if start <= jetzt:
            continue
        tag = start.astimezone(OST).date().isoformat()
        if tag not in tabellen:
            tabellen[tag] = nba_tabelle.tabelle(h.get("tabSpiele", []), tag) if h.get("tabJahr")==jahr else {}
        t["platzTeam"] = tabellen[tag].get(t.get("team"))
        t.pop("offensive", None)
        t.pop("zonenwerte", None)
        if not t.get("matchup") or t["markt"] == "DD":
            continue
        key = t["spiel"]+"|"+t["id"]
        if key not in karten:
            saison.vor(start.astimezone(OST).date().isoformat())
            karten[key] = saison.profil(t, h.get("rollen", {}).get(t["id"], {}), h["spieler"])
        p = karten[key]
        if "wurf" in p or "mit" in p:
            rows = h["spieler"][t["id"]]["tage"]
            t["zonenwerte"] = prognosen(t, p, rows)
            if neu := offensive.prognose(t,p,rows,cache):
                t["offensive"] = neu
    h["wurfkarten"] = karten
    h["offensiveVersion"] = 2
