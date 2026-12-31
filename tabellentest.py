"""Sportlicher Rücktest ohne Quoten. Aufruf mit python tabellentest.py."""

from gold_archiv import C, get
from pathlib import Path
import csv, json, zipfile, gzip
from wurfzonen import QUELLE
import nba_tabelle as nt
import nba, statistics as st
from collections import defaultdict
from datetime import datetime, timedelta

z = zipfile.ZipFile(
    get(
        "https://codeload.github.com/karllennon/NBA-Outcome-Predictor/zip/a5e752ee101cc3f02694966c9c91ade290c74926",
        "reports.zip",
    )
)
alle = []
gruppen = ["1–6", "7–10", "11–15"]


def mittel(rows):
    return st.mean(r[-1] for r in rows)


def korrektur(rows):
    return {g: mittel([r for r in rows if r[3] == g]) - mittel(rows) for g in gruppen}


bericht = []
reports = defaultdict(dict)
for file in z.namelist():
    if "/injury_reports/" not in file or not file.endswith(".csv.gz"):
        continue
    day = file.split("/")[-1][:10]
    if day[:4] not in ("2024", "2025", "2026") or day[5:7] > "04":
        continue
    for row in csv.DictReader(
        gzip.decompress(z.read(file)).decode("utf-8-sig").splitlines()
    ):
        if row["GAME_DATE"] != day or not row["PLAYER"]:
            continue
        try:
            hr, mi = map(int, row["GAME_TIME"][:5].split(":"))
            start = datetime.fromisoformat(day).replace(hour=hr % 12 + 12, minute=mi)
            stamp = datetime.fromisoformat(row["REPORT_TIME"])
        except ValueError:
            continue
        if stamp > start - timedelta(minutes=15):
            continue
        key = day, nba.TEAMS.get(row["TEAM_NAME"].split()[-1])
        reports[key].setdefault(stamp, {})[nba.norm(row["PLAYER"])] = row["STATUS"]
for year in [2024, 2025, 2026]:
    get(
        QUELLE + f"nba_stats_player_game_logs/player_game_logs_{year}.csv",
        f"player_game_logs_{year}.csv",
    )
    by = defaultdict(dict)
    for r in csv.DictReader(open(C / f"player_game_logs_{year}.csv", encoding="utf8")):
        if not float(r["min"] or 0) or not r["season_id"].startswith("2"):
            continue
        by[r["game_date"]][r["player_id"]] = [
            r["player_name"],
            r["team_abbreviation"],
            r["matchup"].split()[-1],
            *[int(r[k]) for k in ("pts", "reb", "ast", "stl", "blk")],
            float(r["min"]),
            int(r["fga"]),
        ]
    hist = {}
    res = []
    spiele = nt.ergebnisse((C / f"player_game_logs_{year}.csv").read_text("utf8"))
    for tag, team in sorted(by.items()):
        if tag[5:7] in ("01", "02", "03", "04"):
            tab = nt.tabelle(spiele, tag)
            rollen = nba.rollenvergleich(hist)
            for pid, row in team.items():
                p = hist.get(pid)
                if not p or p["team"] != row[1] or len(p["tage"]) < 20:
                    continue
                stamps = reports[tag, row[1]]
                if not stamps:
                    continue
                status = stamps[max(stamps)]
                if status.get(nba.norm(row[0]), "Available") != "Available":
                    continue
                if (
                    datetime.fromisoformat(tag)
                    - datetime.fromisoformat(p["tage"][0][0])
                ).days > 10:
                    continue
                prev = p["tage"][:20]
                if st.mean(x[9] for x in prev) >= 18:
                    continue
                for star, v in rollen.get(pid, {}).items():
                    if status.get(nba.norm(hist[star]["name"])) != "Out":
                        continue
                    if star in team or min(map(len, v.values())) < 3:
                        continue
                    if all(
                        st.mean(x[i] for x in v["ohne"])
                        - st.mean(x[i] for x in v["mit"])
                        >= 2
                        for i in [0, 1]
                    ):
                        res.append(
                            [
                                tag,
                                row[0],
                                row[1],
                                tab[row[1]]["gruppe"],
                                tab[row[1]]["rang"],
                                row[3],
                                *[
                                    row[j] - st.mean(x[j] for x in prev)
                                    for j in [8, 9, 3]
                                ],
                            ]
                        )
                        break
        for pid, row in team.items():
            p = hist.setdefault(pid, dict(tage=[]))
            p.update(name=row[0], team=row[1])
            p["tage"].insert(0, [tag, *row[1:]])

    if alle:
        k = korrektur(alle)
        fehler = [r[-1] - mittel(alle) for r in res]
        bericht.append(
            dict(
                jahr=year,
                n=len(res),
                vor=st.mean(map(abs, fehler)),
                nach=st.mean(abs(e - k[r[3]]) for e, r in zip(fehler, res)),
            )
        )
    alle.extend(res)
zuwachs = [
    dict(gruppe=g, n=len(rs), punkte=mittel(rs), minuten=st.mean(r[-3] for r in rs))
    for g in gruppen
    if (rs := [r for r in alle if r[3] == g])
]
Path("data/tabellentest.json").write_text(
    json.dumps(
        dict(test=bericht, delta=korrektur(alle), gruppen=zuwachs), ensure_ascii=False
    ),
    encoding="utf8",
)
