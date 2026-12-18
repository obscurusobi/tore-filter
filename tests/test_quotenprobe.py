from unittest import TestCase
from unittest.mock import patch
import quotenprobe as q


class Probe(TestCase):
    def setUp(self):
        self.start = q.zeit("2026-12-13T16:00:00Z")
        self.e = dict(price=1.5, active=True, createdAt="2026-12-13T16:00:00+01:00")

    def test_zeitliche_grenze(self):
        live = dict(self.e, createdAt=self.start.isoformat(), price=9)
        self.assertEqual(q.preis([live, self.e], self.start)[1]["preis"], 1.5)
        self.assertEqual(q.preis([live], self.start)[0], "zu spät")
        self.assertEqual(q.preis([self.e], self.start, q.zeit("2026-12-13T14:59:59Z"))[0], "zu spät")
        self.assertEqual(q.preis([dict(self.e, createdAt="2026-12-13T14:59:59")], self.start)[0], "Zeit unklar")

    def test_sperre(self):
        neu = dict(self.e, createdAt="2026-12-13T15:59:00Z", active=False)
        self.assertEqual(q.preis([neu, self.e], self.start)[0], "inaktiv")
        self.assertEqual(q.preis([dict(neu, active=True, price=1)], self.start)[0], "ungültig")
        self.assertEqual(q.preis([self.e, self.e], self.start)[0], "mehrdeutig")

    def test_zuordnung(self):
        s = dict(anstoss=self.start.isoformat(), heim="Alpha", gast="Beta")
        f = dict(statusId=2, startTime=s["anstoss"], fixtureId="a",
                 participant1Name="Alpha FC", participant2Name="Beta", trueStartTime=self.e["createdAt"])
        self.assertEqual(q.zeit(q.zuordnung(s, [f])["grenze"]), q.zeit(self.e["createdAt"]))
        self.assertNotIn("fixtureId", q.zuordnung(s, [f, f]))
        self.assertNotIn("fixtureId", q.zuordnung(s, [dict(f, statusId=1)]))

    def test_markt(self):
        m = dict(sportId=10, marketType="totals", marketId=4, handicap=1.5, period="fulltime",
                 outcomes=[dict(outcomeName="Over", outcomeId=7)])
        ids = q.katalog([m, dict(m, period="halftime"), dict(m, playerProp=True)])
        self.assertEqual(ids["1.5"], [["4", "7"]])
        markt = {"4": {"outcomes": {"7": {"players": {"0": [self.e]}}}}}
        s = dict(fixtureId="a", grenze=self.start.isoformat())
        d = dict(fixtureId="a", bookmakers={"winamax.fr": dict(markets=markt)})
        self.assertEqual(q.pruefen(d, s, ids)["status"], "Anbieter fehlt")
        d["bookmakers"][q.ANBIETER] = dict(markets=markt)
        self.assertEqual(q.pruefen(d, s, ids)["maerkte"]["1.5"], "aktiv")
        self.assertEqual(q.pruefen(dict(d, fixtureId="b"), s, ids)["status"], "falsche ID")

    @patch("app.op")
    def test_budget(self, op):
        monat = q.datetime.now(q.timezone.utc).strftime("%Y-%m")
        with self.assertRaises(RuntimeError):
            q.vorbereiten({"oddspapi": {monat: q.app.OP_PRO_MONAT - 1}}, {})
        op.assert_not_called()

    @patch("quotenprobe.time.sleep")
    @patch("app.op")
    def test_wiederholung_ohne_spielplansuche(self, op, pause):
        import json
        import tempfile
        from pathlib import Path
        from contextlib import redirect_stdout
        import io

        cache = Path(__file__).resolve().parents[1] / "data" / "quotenprobe.json"
        op.side_effect = lambda pfad, **args: dict(fixtureId=args["fixtureId"], bookmakers={})
        with tempfile.TemporaryDirectory() as verzeichnis, redirect_stdout(io.StringIO()), \
                patch.object(q, "CACHE", cache), patch.object(q, "Path", return_value=Path(verzeichnis)/"probe.json"):
            self.assertEqual(q.lauf(True), 0)
            daten = json.loads((Path(verzeichnis)/"probe.json").read_bytes())
        self.assertEqual(daten["budget"], 0)
        self.assertEqual(op.call_count, 10)
        self.assertEqual(pause.call_count, 9)
        self.assertTrue(all(c.args == ("historical-odds",) for c in op.call_args_list))
        self.assertTrue(all("maerkte" not in s for s in daten["spiele"].values()))
