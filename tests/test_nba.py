import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone, timedelta
import nba


class TestNBA(unittest.TestCase):
    def setUp(self):
        self.jetzt = datetime(2026, 12, 18, 1, tzinfo=timezone.utc)
        self.p = {
            "1": dict(
                name="Nikola Jokić",
                team="DEN",
                tage=[["2026-12-15", "DEN", "BOS", 30, 10, 3, 1, 1]] * 20,
            )
        }
        self.s = dict(
            id="a",
            commence_time="2026-12-18T02:10:00Z",
            home_team="Denver Nuggets",
            away_team="Atlanta Hawks",
            bookmakers=[
                dict(
                    title="A",
                    markets=[
                        dict(
                            outcomes=[
                                dict(
                                    description="Nikola Jokic",
                                    name=k,
                                    price=1.9,
                                    point=25.5,
                                )
                                for k in ("Over", "Under", "Yes")
                            ]
                        )
                    ],
                )
            ],
        )

    def test_auswertung(self):
        tipps = list(nba.analysieren(self.s, self.p, self.jetzt))
        self.assertEqual([x["auffaellig"] for x in tipps], [True, False, True])
        self.p["1"]["tage"].insert(0, ["2026-12-17", "DEN", "ATL", 24, 9, 10, 0, 1])
        nba.auswerten(tipps, self.p, self.jetzt + timedelta(days=1))
        self.assertEqual([t["wert"] for t in tipps], [24, 24, 1])
        self.assertFalse(nba.doppelt([20, 9, 8, 7, 6]))

    def test_gegenquote(self):
        markt = self.s["bookmakers"][0]["markets"][0]
        markt["key"] = "player_double_double"
        markt["outcomes"] = [dict(description="Nikola Jokic", name=k, price=q)
                             for k, q in [("Yes", 1.4), ("No", 3.0)]]
        tipps = list(nba.analysieren(self.s, self.p, self.jetzt))
        self.assertEqual(len(tipps), 1)
        self.assertEqual(tipps[0]["nein"], {"A": 3.0})
        self.assertEqual(tipps[0]["kurse"], {"A": 1.4})
        markt["outcomes"][1]["price"] = None
        self.assertNotIn("nein", next(nba.analysieren(self.s, self.p, self.jetzt)))

    def test_alt(self):
        self.assertFalse(
            any(
                t["auffaellig"]
                for t in nba.analysieren(
                    self.s, self.p, self.jetzt + timedelta(days=15)
                )
            )
        )

    def test_alle_spiele_ohne_doppelabruf_bis_zum_monatslimit(self):
        for rest, vorhanden, anzahl in [(1, 0, 0), (500, 0, 15), (427, 8, 7)]:
            plan = MagicMock()
            plan.__enter__.return_value.headers = {"x-requests-remaining": str(rest)}
            plan.__enter__.return_value.read.side_effect = [
                nba.json.dumps([dict(self.s, id=str(i)) for i in range(15)])
            ] + [nba.json.dumps(self.s)] * anzahl
            with (
                patch.object(nba, "DATEI"),
                patch.object(nba, "abruf", return_value="{}"),
                patch.object(
                    nba,
                    "statistik",
                    return_value=(
                        {
                            ("1", "2026-12-15"): [
                                "Nikola Jokić",
                                "DEN",
                                "BOS",
                                30,
                                10,
                                3,
                                1,
                                1,
                            ]
                        },
                        0,
                    ),
                ),
                patch.dict(nba.os.environ, THE_ODDS_API_KEY="test"),
                patch.object(nba, "urlopen", return_value=plan) as api,
            ):
                h = {"abfragen": {str(i): str(self.jetzt.date()) for i in range(vorhanden)}}
                nba.aktualisieren(h, self.jetzt)
                self.assertEqual(len(h["abfragen"]), vorhanden + anzahl)
                self.assertEqual(bool(h["meldung"]), rest < 2)
                self.assertEqual(api.call_count, anzahl + 1)

    def test_punkte_bei_knappem_guthaben(self):
        h = {"monat": "2026-12", "rest": 4}
        spiele = [dict(self.s, id=str(i)) for i in range(2)]
        with (patch.object(nba, "DATEI"), patch.object(nba, "statistik", return_value=({("1", "2026-12-15"): ["Spieler", "DEN", "BOS", 20, 2, 1, 0, 0]}, 0)),
              patch.object(nba, "planen"), patch.object(nba, "monatsplan", return_value=(0, 0)),
              patch.object(nba, "api", side_effect=[spiele, *spiele]) as api):
            nba.aktualisieren(h, self.jetzt)
        self.assertEqual([x.kwargs["markets"] for x in api.call_args_list[1:]],
                         ["player_points,player_double_double", "player_points"])
        self.assertEqual(h["ohneDD"], ["Atlanta Hawks – Denver Nuggets"])

    def test_monatsbudget(self):
        # 236 Partien plus 31 Tagesabrufe kosten mit beiden Märkten 503 Credits.
        rest = 500
        spiele = [6,10,8,6,9,5,12,8,6,8,6,8,7,9,8,6,8,7,7,10,4,11,6,7,8,7,9,8,6,8,8]
        gespart = 0
        for i, n in enumerate(spiele):
            danach = spiele[i+1:]
            dd = nba.dd_budget(rest, n, sum(danach), len(danach))
            gespart += n - dd
            rest -= n + dd + 1
            self.assertGreaterEqual(rest, sum(danach) + len(danach))
        self.assertEqual((rest, gespart), (0, 3))
        self.assertEqual(nba.dd_budget(422, 3, 68, 9), 3)
        self.assertEqual(nba.dd_budget(2, 1, 0, 0), 0)

    def test_spielplan_cache_und_ausfall(self):
        jetzt = datetime(2026, 12, 29, 22, tzinfo=timezone.utc)
        h = {"rest": 30}
        with patch.object(nba, "abruf", side_effect=['{"events":[{"id":"a"}]}', OSError(), '{"events":[]}']) as get:
            self.assertEqual(nba.monatsplan(h, jetzt, 5), (16, 2))
            self.assertEqual(nba.monatsplan(h, jetzt, 5), (1, 2))
            self.assertEqual(get.call_count, 3)
            self.assertEqual(nba.monatsplan(h, jetzt + timedelta(days=2), 5), (0, 0))

    def test_frueher_abruf_bleibt_am_spieltag(self):
        h = {"plan": {"tag": "2026-12-18", "termin": "2026-12-18T13:15:00+00:00"}}
        mittag = datetime.fromisoformat("2026-12-18T12:00:00+00:00")
        self.assertFalse(nba.faellig(h, mittag - timedelta(minutes=1)))
        self.assertTrue(nba.faellig(h, mittag))

    def test_ersatzspielplan(self):
        h = {}
        daten = {"events": [{"date": "2026-12-18T20:00Z"}]}
        with patch.object(nba, "abruf", return_value=nba.json.dumps(daten)) as abruf:
            nba.planen(h, [], self.jetzt.date())
            self.assertEqual(h["plan"]["termin"], "2026-12-18T18:15:00+00:00")
            nba.planen(h, [{"commence_time": "2026-12-18T19:00Z"}], self.jetzt.date())
            self.assertEqual(abruf.call_count, 1)

    @patch.object(nba, "abruf", return_value="{}")
    def test_planung(self, abruf):
        tag = self.jetzt.date()
        for start, soll in [
            ("2026-12-19T00:10:00Z", "2026-12-18T22:15:00+00:00"),
            ("2026-12-18T17:40:00Z", "2026-12-18T16:15:00+00:00"),
            (None, "2026-12-18T21:15:00+00:00"),
        ]:
            h = {}
            spiele = [{"commence_time": "2026-12-19T18:00:00Z"}]
            if start:
                spiele.append({"commence_time": start})
            nba.planen(h, spiele, tag)
            self.assertEqual(h["plan"]["termin"], soll)
            termin = datetime.fromisoformat(soll)
            self.assertFalse(nba.faellig(h, termin - timedelta(minutes=81)))
            self.assertTrue(nba.faellig(h, termin - timedelta(minutes=80)))
            self.assertTrue(nba.faellig(h, termin - timedelta(minutes=19)))
            self.assertTrue(nba.faellig(h, termin + timedelta(minutes=34)))
            nba.planen(h, spiele, tag + timedelta(days=1))
            self.assertFalse(nba.faellig(h, termin + timedelta(hours=1)))

    def test_einsatz(self):
        meldung = dict(athlete=dict(displayName="Nikola Jokic"), status="Out", date="2026-12-17")
        daten = dict(timestamp=self.jetzt.isoformat(), injuries=[dict(displayName="Denver Nuggets", injuries=[meldung])])
        h = dict(spieler=self.p, tipps=list(nba.analysieren(self.s, self.p, self.jetzt)))
        with patch.object(nba, "abruf", return_value=nba.json.dumps(daten)):
            nba.pruefe_einsaetze(h, self.jetzt)
        self.assertEqual(h["einsatz"]["status"]["1"][0], "aus")
        self.assertFalse(any(t["auffaellig"] for t in h["tipps"]))
        meldung["status"] = "Day-To-Day"
        self.assertEqual(nba.einsatzbericht(daten,self.p,self.jetzt)["status"]["1"][0], "fraglich")
        self.p["1"]["team"] = "ATL"
        self.assertEqual(nba.einsatzbericht(daten,self.p,self.jetzt)["status"]["1"][0], "unklar")
        with self.assertRaises(ValueError):
            nba.einsatzbericht(daten,self.p,self.jetzt+timedelta(hours=5))
        with patch.object(nba,"abruf",side_effect=TimeoutError), patch("builtins.print"):
            nba.pruefe_einsaetze(h,self.jetzt)
        self.assertFalse(h["einsatz"])
        self.assertFalse(any(t["auffaellig"] for t in h["tipps"]))

    def test_vor_spielbeginn(self):
        def spiel(minuten):
            return {"zeit": (self.jetzt + timedelta(minutes=minuten)).isoformat()}

        h = {"tipps": [spiel(-5), spiel(0), spiel(41)]}
        self.assertFalse(nba.einsatz_faellig(h, self.jetzt))
        h["tipps"].extend([spiel(30), spiel(30)])
        self.assertTrue(nba.einsatz_faellig(h, self.jetzt))
        h["einsatz"] = {"geprueft": self.jetzt.isoformat()}
        self.assertFalse(nba.einsatz_faellig(h, self.jetzt))
        self.assertTrue(nba.einsatz_faellig(h, self.jetzt + timedelta(minutes=20)))
        h["einsatz"] = {}
        self.assertTrue(nba.einsatz_faellig(h, self.jetzt + timedelta(minutes=20)))
        self.assertFalse(nba.einsatz_faellig(h, self.jetzt + timedelta(minutes=42)))

    def test_rollenvergleich(self):
        spieler = {}
        for i in range(10):
            tage = []
            for n in range(15,0,-1):
                if i == 0 and n > 10:
                    continue
                punkte = 32 if i==0 else (16 if n>10 else 8)
                tage.append([f"2026-11-{n:02}", "LAL", "BOS", punkte, 2, 1, 0, 0, 24 if n>10 else 16])
            spieler[str(i)] = dict(team="LAL", tage=tage)
        paar = nba.rollenvergleich(spieler)["1"]
        self.assertEqual(len(paar["0"]["ohne"]), 5)
        self.assertEqual(len(paar["0"]["mit"]), 10)
        self.assertFalse(nba.doppelt([16,2,1,0,0,24]))
        status = {"0":["aus",""]}
        t = dict(markt="Über", linie=12.5)
        self.assertEqual(nba.rollensignal(t,paar,status),1)
        self.assertEqual(nba.rollensignal(t,paar,{"0":["fraglich",""]}),0)
        t["markt"]="Unter"
        self.assertEqual(nba.rollensignal(t,paar,status),-1)
        paar["0"]["ohne"].pop()
        self.assertEqual(nba.rollensignal(t,paar,status),0)

    def test_schaetzung(self):
        tage = [[str(i),"LAL","BOS",20 if i<10 else 8,1,1,0,0,30 if i<5 else 15] for i in range(20)]
        t = dict(serie=[1]*10+[0]*10, markt="Über", linie=15.5, team="LAL", alt=False, kurse={"A":2})
        rollen = {"star":dict(ohne=[[30,20,0,str(i)] for i in range(4)],
                               mit=[[15,8,0,str(i)] for i in range(4,20)])}
        def wert(code):
            return nba.schaetzung(t,dict(tage=tage),rollen,{"star":[code]})
        m = wert("aus")
        self.assertGreater(m["minutenwert"],50)
        self.assertGreater(m["wert"],m["minutenwert"])
        self.assertEqual(wert("fraglich")["wert"],m["minutenwert"])
        t.update(markt="Unter",serie=[0]*10+[1]*10)
        self.assertAlmostEqual(wert("aus")["wert"]+m["wert"],100)
        t.update(markt="DD",serie=[0]*20)
        self.assertEqual(wert("aus")["wert"],0)
        tage[0][8]=0
        self.assertIsNone(wert("aus"))

    def test_ausfallgewicht(self):
        tage = [[str(i),"LAL","BOS",20,2,1,1,1,25] for i in range(20)]
        t = dict(serie=[1]*20, markt="Über", linie=15.5, team="LAL", alt=False, kurse={"A":2})
        rollen = {"a":{"ohne":[[15,8,0,"frueher"]]}}
        status = {"a":["aus"]}
        def modell():
            return nba.schaetzung(t,dict(tage=tage),rollen,status)
        self.assertEqual(modell()["wert"],75)
        self.assertEqual(modell()["vorher"]["wert"],100)
        rollen["a"]["ohne"].extend([[25,20,0,str(i)] for i in range(2)])
        self.assertEqual(modell()["gewicht"],50)
        self.assertEqual(modell()["wert"],83.3)
        rollen["b"]={"ohne":[[15,8,0,"frueher"]]}
        status["b"]=["aus"]
        self.assertEqual(modell()["ohne"],1)
        self.assertEqual(modell()["wert"],75)
        self.assertEqual(modell()["vorher"]["wert"],100)
        rollen["b"]["ohne"]=[]
        self.assertEqual(modell()["wert"],100)
        self.assertEqual(modell()["ohne"],0)
