import unittest
from datetime import datetime, timedelta, timezone

import nba


class GoldTest(unittest.TestCase):
    def test_gold_vor_beginn_aktualisieren_dann_einfrieren(self):
        jetzt = datetime(2026, 12, 21, 21, tzinfo=timezone.utc)
        start = jetzt + timedelta(hours=2)
        vergleich = dict(mit=[[20, 10]]*3, ohne=[[22, 12]]*3)
        status = {"a":["aus"], "b":["aus"], "c":["fraglich"]}
        personen = {pid:dict(team="MIL", tage=[["2026-12-19"]]) for pid in "abcp"}
        h = dict(stand="2026-12-20", spieler=personen, rollen={"p":dict.fromkeys("abc", vergleich)},
                 einsatz=dict(stand=jetzt.isoformat(), status=status),
                 tipps=[dict(id="p", spiel="1", zeit=start.isoformat())]*2)
        nba.gold_sichern(h, jetzt)
        self.assertEqual(h["gold"]["1"], {"p":["a","b"]})
        status["p"] = ["fraglich"]
        nba.gold_sichern(h, jetzt)
        self.assertFalse(h["gold"]["1"])
        del status["p"], status["b"]
        nba.gold_sichern(h, jetzt)
        del status["a"]
        nba.gold_sichern(h, start)
        self.assertEqual(h["gold"]["1"], {"p":["a"]})
        self.assertEqual(h["goldForm"]["1"]["p"], [
            dict(name="a", minuten=2, punkte=2, mit=3, ohne=3)])
