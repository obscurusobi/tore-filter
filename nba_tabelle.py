"""Conference-Ränge aus vor dem Spieltag abgeschlossenen Partien."""

from collections import defaultdict
import csv
from datetime import datetime
from io import StringIO

OST = "ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS".split()
WEST = "DAL DEN GSW HOU LAC LAL MEM MIN NOP OKC PHX POR SAC SAS UTA".split()


def ergebnisse(text):
    spiele = {}
    for r in csv.DictReader(StringIO(text)):
        if r["season_id"].startswith("2") and r["wl"] in ("W", "L"):
            spiele[r["game_date"], r["team_abbreviation"]] = int(r["wl"] == "W")
    return [[tag, team, sieg] for (tag, team), sieg in sorted(spiele.items())]


def tabelle(spiele, tag):
    bilanz = defaultdict(lambda: [0, 0])
    for datum, team, sieg in spiele:
        if datum < tag:
            bilanz[team][1 - sieg] += 1
    aus = {}
    for gruppe in (OST, WEST):
        if not all(sum(bilanz[t]) for t in gruppe):
            continue

        def rate(t):
            return bilanz[t][0] / sum(bilanz[t])

        for t in gruppe:
            rang = 1 + sum(rate(k) > rate(t) for k in gruppe)
            aus[t] = dict(
                rang=rang,
                gruppe="1–6" if rang <= 6 else "7–10" if rang <= 10 else "11–15",
                konferenz="Ost" if gruppe == OST else "West",
                bilanz=bilanz[t],
            )
    return aus


def bereinigt(archiv):
    return [
        t
        for t in archiv
        if t.get("kurse")
        and all(k and k != "PropEdge" and q > 1 for k, q in t["kurse"].items())
        and t.get("stand")
        and datetime.fromisoformat(t["stand"]) < datetime.fromisoformat(t["zeit"])
    ]
