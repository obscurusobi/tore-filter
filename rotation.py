"""Spielzeit zu fünft und Wurfanteile im Team aus früheren Spielen."""
import csv
import offensive
from collections import defaultdict
from io import StringIO


def zeiten(text):
    wechsel = defaultdict(lambda: defaultdict(list))
    for r in csv.DictReader(StringIO(text)):
        a, b = float(r["clock_in"]), float(r["clock_out"])
        if a > b:
            wechsel[r["game_id"], r["team_id"]][r["period"]].append((a, b, r["player_id"]))
    daten = {}
    for key, abschnitte in wechsel.items():
        gruppen = defaultdict(float)
        for abschnitt in abschnitte.values():
            grenzen = sorted({x for a, b, _ in abschnitt for x in (a, b)})
            for links, rechts in zip(grenzen, grenzen[1:]):
                ids = tuple(sorted(i for a, b, i in abschnitt if a >= rechts and b <= links))
                if len(set(ids)) == len(ids) == 5:
                    gruppen[ids] += rechts-links
        daten[key] = gruppen
    return daten


def wurf(gruppen, r):
    if r["full_lineup"] != "true" or r["matched"] != "true":
        return
    ids = tuple(sorted(r[f"off_player_{i}"] for i in range(1, 6)))
    if r["shooter_id"] in ids:
        a = gruppen[r["game_id"], r["team_id"]].setdefault(ids, [0]*10)
        i = ids.index(r["shooter_id"])
        a[i] += 1
        if r["made"] == "true":
            a[i+5] += int(r["shot_value"])


def pruefen(zeiten, gruppen, personen):
    if not zeiten or not gruppen or not set(gruppen) <= set(zeiten):
        return []
    summen = defaultdict(int)
    dauer = defaultdict(float)
    for ids, sek in zeiten.items():
        for i, pid in enumerate(ids):
            dauer[pid] += sek
            if ids in gruppen:
                summen[pid] += gruppen[ids][i]
    if set(dauer) != set(personen) or any(
            summen[pid] != r[1] or abs(dauer[pid]/60-r[0]) > 1.1 for pid, r in personen.items()):
        return []
    return [[list(ids), round(sek, 2), gruppen.get(ids, [0]*10)] for ids, sek in zeiten.items()]


def berechnen(spiele, pid, stars, mit, ohne, m, namen, profil):
    # Nur Spiele mit allen Stars für den Vergleich auf dem Feld / auf der Bank.
    teamwuerfe = [0, 0]
    zeilen = [[0, 0, 0], [0, 0, 0]]
    for tag in sorted(mit):
        for ids, sek, zahlen in spiele[tag][1]:
            if pid not in ids:
                continue
            anzahl = sum(s in ids for s in stars)
            if anzahl not in (0, len(stars)):
                continue
            i = ids.index(pid)
            z = zeilen[int(anzahl == 0)]
            teamwuerfe[int(anzahl == 0)] += sum(zahlen[:5])
            z[0] += sek/60
            z[1] += zahlen[i]
            z[2] += zahlen[i+5]
    if min(z[0] for z in zeilen) < 10:
        return
    # Vergleich derselben Tage wie im Rollenmodell. Pro Teamspiel ergeben
    # die normierten Anteile zusammen 90, auch für neu eingesetzte Spieler.
    def anteile(tage):
        a = defaultdict(float)
        for tag in sorted(tage):
            team = spiele[tag][0]
            gesamt = sum(r[1] for r in team.values())
            for i, r in team.items():
                a[i] += 90*r[1]/gesamt/len(tage)
        return a
    vorher, danach = anteile(mit), anteile(ohne)
    frei = sum(vorher[i] for i in stars)
    if not frei:
        return
    delta = {i: danach[i]-vorher[i] for i in set(vorher)|set(danach) if i not in stars}
    plus = sum(max(0, x) for x in delta.values())
    if not plus:
        return
    # Je nach Stichprobe das bisherige Volumen teilweise ersetzen.
    # Beide Schätzungen betreffen dieselben Würfe, deshalb mitteln.
    a, b = zeilen
    minuten = min(a[0], b[0])
    bank = (b[1]/b[0]*m["minuten"]*m["tempo"]-m["wuerfe"])*minuten/(minuten+120)
    n = min(len(mit), len(ohne))
    verteilt = vorher[pid]+frei*max(0, delta[pid])/plus if delta[pid]>0 else danach[pid]
    team = (verteilt*m["tempo"]-m["wuerfe"])*n/(n+8)
    basis = profil["zusammen"]
    def effekt(x):
        return round(basis+0.5*(1.08*x-profil["rolle"]), 3)
    profil["rotation"] = dict(
        phasen=[[round(minuten, 1), round(fga*36/minuten, 2), round(punkte*36/minuten, 2)]
                for minuten, fga, punkte in zeilen],
        frei=round(frei, 2), vorher=round(vorher[pid], 2), danach=round(danach[pid], 2),
        empfaenger=[[namen.get(i, {}).get("name", i), round(delta[i], 2)]
                    for i in sorted(delta, key=lambda i: (-delta[i], i))[:4] if delta[i]>0],
        punkte=[effekt(bank), effekt(team), effekt((bank+team)/2)])
    offensive.rolle(profil, m, teamwuerfe)
