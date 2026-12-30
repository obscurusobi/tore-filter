import unittest
from datetime import datetime, timedelta, timezone

from nba import bestfilter_sichern


class BestfilterTest(unittest.TestCase):
    def test_wechsel_nur_vor_start(self):
        jetzt = datetime(2026, 12, 30, tzinfo=timezone.utc)
        vergleich = [{"minuten": 6, "punkte": 6}]
        def tipp(spiel, stunden, linie):
            return dict(spiel=spiel, id="p", markt="Über", linie=linie,
                        zeit=(jetzt + timedelta(hours=stunden)).isoformat(),
                        stand=jetzt.isoformat(), kurse={"A": 1.8},
                        matchup=dict(wuerfe=10, defense=120, liga=110, wert=70, abstand=2))

        alt = dict(tipp("alt", -1, 17.5), vergleich=vergleich, wert=10)
        a, b = tipp("a", 1, 16.5), tipp("b", 2, 16.5)
        h = dict(tipps=[a, b], einsatz=dict(stand=jetzt.isoformat()),
                 gold={k: {"p": ["star"]} for k in "ab"},
                 goldForm={k: {"p": vergleich} for k in "ab"})
        self.assertTrue(bestfilter_sichern(h, [alt], jetzt))
        self.assertEqual(a["bestfilter"], "Abwehr · 1,70")
        self.assertFalse(bestfilter_sichern(h, [alt], jetzt))
        alt["wert"] = 20
        start = jetzt + timedelta(hours=1)
        self.assertTrue(bestfilter_sichern(h, [alt], start))
        self.assertEqual(a["bestfilter"], "Abwehr · 1,70")
        self.assertEqual(b["bestfilter"], "Abwehr · ohne Wurffilter")
        h["gold"].clear()
        bestfilter_sichern(h, [alt], start)
        self.assertNotIn("bestfilter", b)
        self.assertIn("bestfilter", a)

    def test_gold172_ohne_abwehrgrenze(self):
        jetzt = datetime(2026, 12, 30, tzinfo=timezone.utc)
        start = jetzt + timedelta(hours=1)
        t = dict(spiel="a", id="p", markt="Über", linie=17.2,
                 zeit=start.isoformat(), stand=jetzt.isoformat(), kurse={"A": 1.8},
                 matchup=dict(wuerfe=10, defense=108, liga=110, wert=70, abstand=2),
                 zonenwerte=[50, 55, 59, 62])
        h = dict(tipps=[t], einsatz=dict(stand=jetzt.isoformat()),
                 gold={"a": {"p": ["star"]}}, wurfkarten={"a|p": {"wurf": [10], "mit": [3]}},
                 goldForm={"a": {"p": [{"minuten": 6, "punkte": 6}]}})
        self.assertTrue(bestfilter_sichern(h, [], jetzt))
        self.assertEqual(t["gold172"], ["Gold B", "Gold C"])
        self.assertNotIn("bestfilter", t)
        t["linie"] = 17.5
        self.assertTrue(bestfilter_sichern(h, [], jetzt))
        self.assertNotIn("gold172", t)
        self.assertEqual(t["goldBasis"], ["Gold B", "Gold C"])
        t["linie"] = 16.5
        h["wurfkarten"]["a|p"].pop("mit")
        self.assertFalse(bestfilter_sichern(h, [], jetzt))
        h["wurfkarten"]["a|p"]["mit"] = [3]
        bestfilter_sichern(h, [], jetzt)
        h["gold"].clear()
        self.assertFalse(bestfilter_sichern(h, [], start))
        self.assertEqual(t["gold172"], ["Gold B", "Gold C"])
        self.assertEqual(t["goldBasis"], ["Gold B", "Gold C"])
