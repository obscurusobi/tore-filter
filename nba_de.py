"""Deutsche Anbieter. Nur aktuelle Angebote für genau einen Spieler und eine Linie."""

from datetime import datetime, timedelta, timezone
from math import isfinite
import os

DE = {
    "tipico_de": "Tipico DE",
    "winamax_de": "Winamax DE",
    "betano_de": "Betano DE",
    "bwin_de": "bwin DE",
    "interwetten_de": "Interwetten DE",
    "merkurbets_de": "Merkur Bets DE",
}
OP = {
    "tipico": "Tipico DE",
    "winamax.de": "Winamax DE",
    "betano.de": "Betano DE",
    "bwin.de": "bwin DE",
    "bet365.de": "bet365 DE",
    "888sport.de": "888sport DE",
    "sportwetten.de": "sportwetten.de",
    "betway.de": "Betway DE",
}
ART = {
    "playertotals-points": "player_points",
    "players-doubledouble": "player_double_double",
    "totals": "totals",
}


def katalog(ms):
    return {
        str(m["marketId"]): [
            ART[m["marketType"]],
            m.get("handicap"),
            {str(o["outcomeId"]): o["outcomeName"] for o in m["outcomes"]},
        ]
        for m in ms
        if m.get("sportId") == 11
        and m.get("period") == "result"
        and m.get("marketType") in ART
        and m.get("playerProp") == (m["marketType"] != "totals")
    }


def angebote(daten, maerkte):
    result = []
    for slug, name in OP.items():
        b = daten.get("bookmakerOdds", {}).get(slug, {})
        if b.get("bookmakerIsActive") is False:
            continue
        gruppen = {}
        for mid, m in b.get("markets", {}).items():
            if mid not in maerkte or not m.get("marketActive"):
                continue
            art, linie, seiten = maerkte[mid]
            for oid, o in m.get("outcomes", {}).items():
                seite = seiten.get(oid)
                if seite not in ("Yes", "No", "Over", "Under"):
                    continue
                for pid, p in o.get("players", {}).items():
                    preis = p.get("price")
                    if (
                        not p.get("active")
                        or not isinstance(preis, (float, int))
                        or not isfinite(preis)
                        or preis <= 1
                    ):
                        continue
                    a = dict(name=seite, price=preis)
                    if art != "totals":
                        person = p.get("playerName")
                        if not person or pid == "0":
                            continue
                        a["description"] = " ".join(
                            reversed([x.strip() for x in person.split(",", 1)])
                        )
                    elif pid != "0":
                        continue
                    if art != "player_double_double":
                        if not isinstance(linie, (float, int)) or linie <= 0:
                            continue
                        a["point"] = linie
                    gruppen.setdefault(art, []).append(a)
        if gruppen:
            result.append(
                dict(
                    title=name,
                    markets=[dict(key=k, outcomes=v) for k, v in gruppen.items()],
                )
            )
    return result


def deutsch(event):
    event["bookmakers"] = [b for b in event["bookmakers"] if "key" not in b or b["key"] in DE]
    for b in event["bookmakers"]:
        if b.get("key") in DE:
            b["title"] = DE[b["key"]]
    return event


def zuordnen(s, spiele):
    start = datetime.fromisoformat(s["commence_time"])

    def team(x):
        return x.lower().split()[-1]

    treffer = [
        f
        for f in spiele
        if f.get("statusId") == 0
        and f.get("fixtureId")
        and abs(datetime.fromisoformat(f["startTime"]) - start) <= timedelta(minutes=20)
        and team(f["participant1Name"]) == team(s["home_team"])
        and team(f["participant2Name"]) == team(s["away_team"])
    ]
    return treffer[0] if len(treffer) == 1 else None


def laden(h, offen, jetzt):
    if not offen or not os.getenv("ODDSPAPI_KEY"):
        return {}
    import app

    monat = jetzt.strftime("%Y-%m")
    verlauf = app.laden()
    konto = verlauf.setdefault("oddspapi", {})
    nba = h.setdefault("deBudget", {})
    # Gemeinsamer Zähler mit Fußball. Mindestens 100 der 220 lokalen Abrufe für Fußball.
    from calendar import monthrange

    tage = monthrange(jetzt.year, jetzt.month)[1] - jetzt.day
    frei = min(app.OP_PRO_MONAT - konto.get(monat, 0), 120 - nba.get(monat, 0))
    budget = max(0, (frei + tage) // (tage + 1))
    result = {}
    if budget < 2:
        return result

    def holen(pfad, **params):
        nonlocal budget
        budget -= 1
        konto[monat] = konto.get(monat, 0) + 1
        nba[monat] = nba.get(monat, 0) + 1
        return app.op(pfad, **params)

    try:
        if h.get("deMonat") != monat or not h.get("deKatalog"):
            h["deKatalog"] = katalog(holen("markets", sportId=11))
            h["deMonat"] = monat
        spiele = holen(
            "fixtures",
            sportId=11,
            **{
                "from": jetzt.date().isoformat(),
                "to": (jetzt.date() + timedelta(days=2)).isoformat(),
            },
        )
        for s in offen:
            if budget <= 0:
                break
            f = zuordnen(s, spiele)
            if not f:
                continue
            grenze = min(
                datetime.fromisoformat(s["commence_time"]),
                datetime.fromisoformat(f["startTime"]),
            )
            if datetime.now(timezone.utc) >= grenze:
                continue
            daten = holen("odds", fixtureId=f["fixtureId"])
            if (
                daten.get("fixtureId") != f["fixtureId"]
                or daten.get("statusId") != 0
                or datetime.now(timezone.utc) >= grenze
            ):
                continue
            result[s["id"]] = angebote(daten, h["deKatalog"])
            print(
                "DE-Angebote",
                s["home_team"],
                [
                    (b["title"], [m["key"] for m in b["markets"]])
                    for b in result[s["id"]]
                ],
            )
    except Exception as exc:
        print("::warning::NBA-DE-Abruf", type(exc).__name__)
    finally:
        app.speichern(verlauf)
    return result
