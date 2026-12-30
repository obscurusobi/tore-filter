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

    def test_tageslimit(self):
        from nba import gold_plaetze
        jetzt = datetime(2026, 12, 30, 18, tzinfo=timezone.utc)
        def angebot(i):
            return dict(zeit=(jetzt+timedelta(hours=i)).isoformat(), name=str(i),
                        linie=10.5, goldBasis=["Gold B", "Gold C"], kurse={"q":1.7+i/100})
        a = [angebot(i) for i in range(1, 8)]
        a.append(angebot(25))
        self.assertTrue(gold_plaetze(a, jetzt))
        self.assertEqual([x.get("goldPlatz") for x in a], [1,2,3,4,5,6,None,1])
        a[1].pop("goldBasis")
        a[6]["kurse"]["q"] = 1.70
        gold_plaetze(a, jetzt+timedelta(hours=1))
        self.assertEqual([x.get("goldPlatz") for x in a], [1,None,3,4,5,6,2,1])

    def test_zukunft_gemeinsamer_start(self):
        from nba import zukunft_sichern
        jetzt = datetime(2026, 12, 30, 21, tzinfo=timezone.utc)
        start = jetzt + timedelta(hours=4)
        t = dict(zeit=start.isoformat(), goldBasis=["Gold B", "Gold C"],
                 gold172=["Gold B"], goldPlatz=5, kurse={"q": 1.8},
                 zonenwerte=[0, 0, 0, 61])
        basis = {id(t): (t, 1.8, True)}
        self.assertTrue(zukunft_sichern([t], basis, jetzt))
        self.assertEqual(t["zukunft1"]["gruppen"],
                         ["gold", "top5", "top6", "p40", "p0", "p5", "abwehr", "eng"])
        t.update(goldPlatz=6, zonenwerte=[0, 0, 0, 42])
        self.assertTrue(zukunft_sichern([t], {}, jetzt))
        self.assertEqual(t["zukunft1"]["gruppen"], ["gold", "top6", "p40"])
        t.pop("goldBasis")
        self.assertFalse(zukunft_sichern([t], {}, start))
        self.assertEqual(t["zukunft1"]["quote"], 1.8)
        vorher = dict(t, zeit=(jetzt-timedelta(days=1)).isoformat(), goldBasis=["Gold B"])
        vorher.pop("zukunft1")
        self.assertFalse(zukunft_sichern([vorher], {}, jetzt-timedelta(days=2)))
        self.assertNotIn("zukunft1", vorher)
