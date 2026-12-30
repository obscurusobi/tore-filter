"""Offline-Tests für Suche, Verlauf, Kontingent und Fehlerfälle."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import app


def team(i):
    return {"id": i, "name": ["", "Alpha", "Beta", "Gamma", "Delta", "Omega"][i]}


def spiel(i, a, b, zeit, fertig=True):
    return {"id": i, "homeTeam": team(a), "awayTeam": team(b), "utcDate": zeit.isoformat(),
            "status": "FINISHED" if fertig else "TIMED", "competition": {"name": "Testliga"},
            "score": {"fullTime": {"home": 2, "away": 2}}}


class TestApp(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        self.log = io.StringIO()
        self.start = datetime.now(timezone.utc) + timedelta(days=1)
        self.kommend = [spiel(10, 1, 2, self.start, False), spiel(20, 3, 4, self.start, False)]
        self.plan = [dict(fixtureId=m["id"], startTime=m["utcDate"],
                          participant1Name=m["homeTeam"]["name"], participant2Name=m["awayTeam"]["name"])
                     for m in self.kommend]
        self.markt = [dict(sportId=10, marketType="totals", period="fulltime", handicap=i + .5,
                           marketId=i, outcomes=[dict(outcomeName="Over", outcomeId=i)]) for i in (1, 2)]
        self.aufrufe = []
        self.preise = {"bookmakerOdds": {app.BOOKMAKER: {"markets": {
            i: {"outcomes": {i: {"players": {"0": {"price": 1.8, "active": i == "1"}}}}}
            for i in ("1", "2")}}}}
        self.echte_op = app.op
        for kontext in (redirect_stdout(self.log), patch.object(app, "fd", self.fd),
                        patch.object(app, "op", self.op),
                        patch("urllib.request.urlopen", side_effect=AssertionError("Netzzugriff"))):
            kontext.__enter__()
            self.addCleanup(kontext.__exit__, None, None, None)

    def fd(self, pfad, **params):
        gestern = self.start - timedelta(days=2)
        if pfad == "/matches":
            if params.get("status") == "FINISHED":
                return {"matches": [spiel(10, 1, 2, gestern)]}
            return {"matches": self.kommend}
        if pfad.endswith("/head2head"):
            return {"matches": [spiel(51, 1, 2, gestern)]}
        tid = int(pfad.split("/")[2])
        return {"matches": [spiel(tid * 100 + i, tid, 5, gestern - timedelta(days=i)) for i in range(5)]}

    def op(self, pfad, **params):
        self.aufrufe.append(pfad)
        if pfad == "odds" and isinstance(self.preise, Exception):
            raise self.preise
        return {"markets": self.markt, "fixtures": self.plan, "odds": self.preise}[pfad]

    def test_quotenanalyse_ohne_zusatzabruf(self):
        self.markt[0]["outcomes"].append(dict(outcomeName="Under", outcomeId=9))
        markt = self.preise["bookmakerOdds"][app.BOOKMAKER]["markets"]["1"]["outcomes"]
        markt["1"]["players"]["0"]["price"] = 1.2
        markt["9"] = {"players": {"0": {"price": 4.5}}}
        app.main()
        self.assertEqual(self.aufrufe, ["markets", "fixtures", "odds", "odds"])
        t = app.laden()["spiele"]["10"]["erste_tipps"]["quote"]
        self.assertEqual(t["unter"], 4.5)
        self.assertAlmostEqual(t["modell_v1"], (1 + app.p_ueber(4, 1.5))/2)
        html = Path("public/index.html").read_text(encoding="utf8")
        for text in ("Benötigt 83,33 %", "ohne Marge 78,95 %", "Aufschlag 5,56 %", "Brier"):
            self.assertIn(text, html)
        markt["1"]["players"]["0"]["price"] = 1.3
        markt["9"]["players"]["0"]["active"] = False
        app.main()
        html = Path("public/index.html").read_text(encoding="utf8")
        self.assertIn("Erste Quote 1,20 → letzter Abruf 1,30", html)
        self.assertNotIn("Marktschätzung ohne Marge", html)
        self.assertEqual(app.laden()["spiele"]["10"]["erste_tipps"]["quote"], t)

    def test_gegentorfilter_15(self):
        def form(n):
            return {"spiele": [{"fremde": x} for x in [2, 2, 2, 1, n]]}

        s = {"a": form(1), "b": form(1)}
        self.assertTrue(app.gegentortest(s, app.MIN_GEGENTORE_TEST_15)["passt"])
        s["b"] = form(0)
        self.assertFalse(app.gegentortest(s, app.MIN_GEGENTORE_TEST_15)["passt"])
        self.assertTrue(app.gegentortest(s)["passt"])

        # Nur die 1,5-Linie ist ein Kandidat. Zwei Tore ergeben einen Treffer.
        with patch.object(app, "MIN_SUMME_25", 10):
            app.main()
        seite = Path("public/index.html").read_text(encoding="utf8")
        self.assertIn("Gegentorfilter ✓ Über 1,5", seite)
        self.assertNotIn("Gegentorfilter ✓ Über 2,5", seite)
        h = app.laden()
        h["spiele"]["10"]["ergebnis"] = [1, 1]
        h["spiele"]["20"]["erste_tipps"]["quote"].pop("gegentortest")
        bilanz = app.fussballtest.gegentorbilanz(h, app.BERLIN, app.p_ueber, 1.6, markt=0)
        self.assertIn("1 von 1 Ersttipps", bilanz)
        self.assertIn("0,80 €", bilanz)
        self.assertIn("0 von 0 Ersttipps", app.fussballtest.gegentorbilanz(h, app.BERLIN, app.p_ueber, 1))

    def test_gegentorfilter(self):
        def form(tore):
            return {"spiele": [{"fremde": x} for x in tore]}

        s = {"a": form([0, 0, 0, 0, 5]), "b": form([1] * 5)}
        self.assertTrue(app.gegentortest(s)["passt"])
        s["b"] = form([1, 1, 1, 1, 0])
        self.assertFalse(app.gegentortest(s)["passt"])
        self.assertIsNone(app.gegentortest({"a": form([]), "b": s["b"]}))

        self.preise["bookmakerOdds"][app.BOOKMAKER]["markets"]["2"]["outcomes"]["2"]["players"]["0"]["active"] = True
        app.main()
        self.assertEqual(self.aufrufe, ["markets", "fixtures", "odds", "odds"])
        seite = Path("public/index.html").read_text(encoding="utf8")
        self.assertIn("Gegentorfilter ✓", seite)
        self.assertIn("2 von 2 Ersttipps", seite)
        h = app.laden()
        tipp = h["spiele"]["10"]["erste_tipps"]["quote25"]
        self.assertEqual(tipp["gegentortest"], {"heim": 2, "gast": 2, "passt": True})
        h["spiele"]["20"]["erste_tipps"]["quote25"].pop("gegentortest")
        app.speichern(h)
        with patch.object(app, "gegentortest", side_effect=AssertionError("Nachträgliche Auswahl")):
            app.main()
        h = app.laden()
        h["spiele"]["10"]["ergebnis"] = [2, 1]
        bilanz = app.fussballtest.gegentorbilanz(h, app.BERLIN, app.p_ueber, 1)
        self.assertIn("1 von 1 Ersttipps", bilanz)
        self.assertIn("0,80 €", bilanz)
        h["spiele"]["10"]["ausgefallen"] = True
        self.assertIn("0 von 0 Ersttipps", app.fussballtest.gegentorbilanz(h, app.BERLIN, app.p_ueber, 1))

    def test_verlauf_und_ergebnis(self):
        app.main()
        h = app.laden()
        s = h["spiele"]["10"]
        self.assertEqual(len(s["statistik"]["heim"]["spiele"]), 5)
        self.assertEqual(len(s["statistik"]["gast"]["spiele"]), 5)
        self.assertEqual(s["statistik"]["direkte_duelle"]["anzahl"], 1)
        self.assertTrue(s['kandidat25'])
        tipp = s['erste_tipps']['quote25']
        self.assertEqual(tipp['p25_neu'], app.kalibriert25(tipp['p25']))
        self.assertIn('Kalibrierte Schätzung', Path('public/index.html').read_text(encoding='utf8'))
        self.assertEqual(s["quote"], 1.8)
        self.assertIsNone(s["quote25"])
        self.assertIn("Quote inaktiv", self.log.getvalue())
        self.assertIn("1,80", Path("public/index.html").read_text(encoding="utf-8"))
        self.plan.clear()
        app.main()
        neu = app.laden()["spiele"]["10"]
        self.assertEqual(neu["quote_stand"], s["quote_stand"])
        self.assertEqual(neu["quote"], 1.8)
        self.assertIn("Keine Zuordnung", self.log.getvalue())
        s["anstoss"] = (self.start - timedelta(days=2)).isoformat()
        app.speichern(h)
        self.kommend.clear()
        self.aufrufe.clear()
        app.main()
        fertig = app.laden()["spiele"]["10"]
        self.assertEqual(fertig["ergebnis"], [2, 2])
        self.assertEqual(fertig["statistik"], s["statistik"])
        self.assertEqual(self.aufrufe, [])

    def test_preisquelle_und_erster_tipp(self):
        markt = self.preise["bookmakerOdds"][app.BOOKMAKER]["markets"]
        preis = markt["1"]["outcomes"]["1"]["players"]["0"]
        preis.update(bookmakerChangedAt="2020-05-01T13:00:00+02:00", changedAt="2020-05-01T11:00:01Z")
        self.plan[0]["fixtureId"] = "op-10"
        app.main()
        alt = app.laden()["spiele"]["10"]
        q = alt["quote_quelle"]
        self.assertEqual(q["fixtureId"], "op-10")
        self.assertEqual(q["anbieterzeit"], "2020-05-01T11:00:00+00:00")
        self.assertEqual(q["oddspapizeit"], "2020-05-01T11:00:01+00:00")
        self.assertEqual(q["abruf"], alt["quote_stand"])
        self.assertEqual(q["anbieter"], app.BOOKMAKER)
        self.assertEqual(q["linie"], 1.5)
        self.assertEqual(alt["erste_tipps"]["quote"]["quelle"], q)
        self.assertIsNone(alt["erste_tipps"]["quote25"]["preis"])
        preis.update(price=2.15, changedAt="kaputt", bookmakerChangedAt=self.start.isoformat())
        markt["2"]["outcomes"]["2"]["players"]["0"]["active"] = True
        app.main()
        neu = app.laden()["spiele"]["10"]
        self.assertEqual(neu["erste_tipps"], alt["erste_tipps"])
        self.assertEqual(neu["quote"], 2.15)
        self.assertIsNone(neu["quote_quelle"]["anbieterzeit"])
        self.assertIsNone(neu["quote_quelle"]["oddspapizeit"])
        self.assertEqual(neu["quote25_quelle"]["linie"], 2.5)

    def test_id_ohne_preis_und_falsche_antwort(self):
        self.preise["fixtureId"] = "fremd"
        with patch.object(app, "OP_PRO_LAUF", 3):
            app.main()
        spiele = app.laden()["spiele"]
        for nr in (10, 20):
            self.assertEqual(spiele[str(nr)]["fixtureId"], nr)
            self.assertIsNone(spiele[str(nr)]["quote"])
        self.assertEqual(self.aufrufe, ["markets", "fixtures", "odds"])

    def test_nur_filterknoepfe_wechseln_die_tippart(self):
        # Auch article trägt data-art. Ein Klick auf details darf den Tag nicht löschen.
        self.assertIn("document.querySelectorAll('button[data-art]')", app.SKRIPT)
        self.assertNotIn("document.querySelectorAll('[data-art]')", app.SKRIPT)

    def test_heimpreis_aus_gleichem_abruf(self):
        self.plan[0]["statusId"] = 0
        self.markt.append(dict(sportId=10, marketType="1x2", period="fulltime", marketId=1,
                               outcomes=[dict(outcomeName="1", outcomeId=1)]))
        x = dict(heim="Alpha", gast="Beta", zeit=self.start.isoformat())
        t = dict(heim="Alpha", gast="Beta", anstoss=self.start, quote=None, quote25=None, kandidat25=False)
        app.quoten([t], {}, [x])
        self.assertEqual(x["quote"], 1.8)
        self.assertEqual(self.aufrufe, ["markets", "fixtures", "odds"])

    def test_zuordnung(self):
        self.plan[0]["participant1Name"] = "Unbekannt"
        app.main()
        self.assertIn("Teamnamen zu verschieden", self.log.getvalue())
        self.assertEqual(self.aufrufe, ["markets", "fixtures", "odds"])
        self.assertIn("Zugeordnet: 1", self.log.getvalue())

    def test_budget(self):
        with patch.object(app, "OP_PRO_LAUF", 3), patch.object(app, "OP_PRO_MONAT", 5):
            app.main()
            app.main()
        self.assertEqual(self.aufrufe, ["markets", "fixtures", "odds"])
        self.assertEqual(sum(app.laden()["oddspapi"].values()), 3)
        self.assertEqual(len(app.laden()["spiele"]), 2)
        self.assertIn("Quotenlimit", self.log.getvalue())

    def test_abbruch_bei_429(self):
        self.preise = HTTPError("https://example.invalid/?apiKey=GEHEIM", 429, "GEHEIM", {}, None)
        app.main()
        self.assertEqual(len(self.aufrufe), 3)
        self.assertEqual(sum(app.laden()["oddspapi"].values()), 3)
        self.assertNotIn("GEHEIM", self.log.getvalue())
        self.assertIn("HTTP 429", self.log.getvalue())

    def test_fehlender_buchmacher(self):
        self.preise = {"bookmakerOdds": {}}
        app.main()
        self.assertIn(app.BOOKMAKER + " fehlt", self.log.getvalue())

    def test_keine_maerkte(self):
        self.markt.clear()
        app.main()
        self.assertEqual(self.aufrufe, ["markets"])
        self.assertIn("Quoten derzeit nicht abrufbar", Path("public/index.html").read_text(encoding="utf-8"))

    def test_beschaedigter_verlauf_bleibt_erhalten(self):
        Path("data").mkdir()
        Path(app.HISTORIE).write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            app.main()
        self.assertEqual(Path(app.HISTORIE).read_text(), "{")

    def test_wiederholungen(self):
        fehler = HTTPError("https://example.invalid", 503, "", {}, None)
        with patch("time.sleep"), patch("urllib.request.urlopen") as netz:
            netz.side_effect = [fehler, TimeoutError(), io.BytesIO(b"{}")]
            self.assertEqual(app.get(app.FD + "/matches"), {})
            self.assertEqual(netz.call_count, 3)
            netz.side_effect = [fehler]
            with self.assertRaises(HTTPError), patch.dict(os.environ, ODDSPAPI_KEY="test"):
                self.echte_op("markets")
            self.assertEqual(netz.call_count, 4)
