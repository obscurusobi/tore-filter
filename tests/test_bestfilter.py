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
