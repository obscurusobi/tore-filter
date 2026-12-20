"""Gegnerprofil aus abgeschlossenen Boxscores. Keine Zuordnung einzelner Verteidiger."""

from collections import defaultdict
from statistics import mean, pstdev, NormalDist


def grenze(x, lo, hi):
    return min(hi, max(lo, x))


def profile(spieler):
    # Zeile: Datum, Team, Gegner, PTS, REB, AST, STL, BLK, MIN,
    # FGA, 3PA, FTA, OREB, TOV, Position
    teams = defaultdict(list)
    for p in spieler.values():
        for r in p["tage"]:
            if len(r) >= 15 and r[8] > 0:
                teams[tuple(r[:3])].append(r)
    werte = defaultdict(list)
    pos = defaultdict(list)

    def besitz(rows):
        return sum(r[9] + 0.44 * r[11] - r[12] + r[13] for r in rows)

    for (tag, team, gegner), rows in teams.items():
        andere = teams.get((tag, gegner, team), [])
        minuten = sum(r[8] for r in rows)
        if minuten < 230 or sum(r[8] for r in andere) < 230:
            continue
        angriffe = (besitz(rows) + besitz(andere)) / 2
        if not 70 < angriffe < 160:
            continue
        tempo = angriffe * 240 / minuten
        werte[gegner].append(
            [tempo]
            + [100 * sum(r[i] for r in rows) / angriffe for i in (3, 9, 10, 11, 4, 5)]
        )
        for r in rows:
            if r[14]:
                pos[gegner, r[14]].append(r)
    if len(werte) < 20:
        return {}

    def schnitt(rows):
        return list(map(mean, zip(*rows)))

    liga = schnitt([r for team in werte.values() for r in team])

    def rate(rows):
        return sum(r[3] for r in rows) / sum(r[8] for r in rows)

    mittel = {
        k: rate([r for (_, p), rs in pos.items() if p == k for r in rs])
        for k in {p for _, p in pos}
    }
    ergebnis = {}
    for team, rows in werte.items():
        if len(rows) < 8:
            continue
        profil = schnitt(rows)
        faktor = [
            1 + (v / b - 1) * len(rows) / (len(rows) + 15) if b else 1
            for v, b in zip(profil, liga)
        ]
        rollen = {}
        for k, b in mittel.items():
            rs = pos[team, k]
            if len(rs) >= 15 and b:
                rollen[k] = grenze(
                    1 + (rate(rs) / b - 1) * len(rs) / (len(rs) + 80), 0.88, 1.12
                )
        ergebnis[team] = dict(
            n=len(rows),
            tempo=profil[0],
            defense=profil[1],
            liga=liga[1],
            f=faktor,
            pos=rollen,
        )
    return ergebnis


def prognose(t, p, rollen, profile):
    m = t.get("modell")
    if not m or not profile:
        return None
    team = t["team"]
    gegner = next((x for x in t["teams"] if x != team), None)
    if team not in profile or gegner not in profile:
        return None
    rows = p["tage"][:20]
    if len(rows) != 20 or any(len(r) < 17 or r[8] <= 0 for r in rows):
        return None
    geg = profile[gegner]
    pos = next((r[14] for r in rows if r[14]), "")
    position = geg["pos"].get(pos)
    pace, fpts, ffga, f3, fft, freb, fast = geg["f"]
    tempo = (pace + profile[team]["f"][0]) / 2

    # Feldwurfvolumen je Minute, zuletzt gespielte Partien stärker gewichtet.
    def rolle(rs):
        minuten = sum(r[8] for r in rs)
        return [minuten / len(rs)] + [
            sum(r[i] for r in rs) / minuten for i in (9, 10, 11, 4, 5)
        ]

    basis = [0.65 * a + 0.35 * b for a, b in zip(rolle(rows), rolle(rows[:5]))]
    stars = m.get("stars", [])
    if stars:
        tage = set.intersection(
            *[{r[3] for r in rollen[star]["ohne"]} for star in stars]
        )
        ohne = [r for r in rows if r[0] in tage]
        rest = [r for r in rows if r[0] not in tage]
        if ohne and rest:
            w = m["gewicht"] / 100
            basis = [w * a + (1 - w) * b for a, b in zip(rolle(ohne), rolle(rest))]
    minuten, fga, drei, fta, reb, ast = basis
    minuten = min(48, minuten)
    # Der Positionswert ist eine Näherung. Team- und Positionsabweichung
    # werden gemittelt, damit derselbe Effekt nicht doppelt zählt.
    abwehr = fpts if position is None else 0.6 * fpts + 0.4 * position
    versuche = minuten * fga * ffga * tempo
    dreier = min(versuche, minuten * drei * f3 * tempo)
    frei = minuten * fta * fft * tempo
    nutzung = sum(r[9] + 0.44 * r[11] for r in rows)
    if nutzung < 30:
        return None
    # Individuelle Trefferquoten mit kleinen Stützwerten für seltene Würfe.
    q3 = (sum(r[15] for r in rows) + 3.6) / (sum(r[10] for r in rows) + 10)
    qft = (sum(r[16] for r in rows) + 3.9) / (sum(r[11] for r in rows) + 5)
    q2 = (sum((r[3] - 3 * r[15] - r[16]) / 2 for r in rows) + 5.4) / (
        sum(r[9] - r[10] for r in rows) + 10
    )
    punkte = (2 * (versuche - dreier) * q2 + 3 * dreier * q3) * (
        abwehr / ffga
    ) ** 0.6 + frei * qft
    rebounds = minuten * reb * tempo * freb
    assists = minuten * ast * tempo * fast
    direkt = [r for r in rows if r[2] == gegner]
    if direkt:
        # Wenige direkte Duelle haben nur geringen Einfluss.
        ppm = sum(r[3] for r in direkt) / sum(r[8] for r in direkt)
        punkte += (ppm * minuten - punkte) * len(direkt) / (len(direkt) + 20)
    if t["markt"] == "DD":
        # Gemeinsam beobachtete Punkte, Rebounds und Assists erhalten.
        ziele = (punkte, rebounds, assists)
        delta = [z - mean(r[i] for r in rows) for i, z in enumerate(ziele, 3)]
        anteil = mean(
            int(
                sum(r[i] + delta[i - 3] >= 9.5 for i in (3, 4, 5))
                + sum(r[i] >= 10 for i in (6, 7))
                >= 2
            )
            for r in rows
        )
    else:
        streuung = max(4, pstdev(r[3] for r in rows))
        unter = NormalDist(punkte, streuung).cdf(t["linie"])
        anteil = unter if t["markt"] == "Unter" else 1 - unter
    wert = 0.6 * m["wert"] + 40 * anteil
    abstand = round(wert - 100 / max(t["kurse"].values()), 1)
    return dict(
        wert=round(wert, 1),
        abstand=abstand,
        auffaellig=sum(t["serie"][:10]) >= 7 and abstand >= 10,
        gegner=gegner,
        position=pos,
        faktor=position,
        spiele=geg["n"],
        defense=geg["defense"],
        liga=geg["liga"],
        tempo=tempo,
        minuten=minuten,
        wuerfe=versuche,
        dreier=dreier,
        frei=frei,
        punkte=punkte,
        reb=rebounds,
        ast=assists,
        direkt=len(direkt),
        anteil=100 * anteil,
    )
