import unittest
import matchup
import nba


class GegnerTest(unittest.TestCase):
    def setUp(self):
        self.p = {
            "tage": [
                [str(i), "AAA", "CCC", 18, 9, 5, 0, 1, 30, 14, 4, 5, 1, 2, "SG", 2, 4]
                for i in range(20)
            ]
        }
        self.t = dict(
            modell={"wert": 50},
            markt="Über",
            linie=17.5,
            team="AAA",
            teams=["AAA", "BBB"],
            serie=[1] * 20,
            kurse={"A": 2},
        )
        self.f = {
            name: dict(n=20, defense=109, liga=112, f=[1] * 7, pos={"SG": 1})
            for name in self.t["teams"]
        }

    def wert(self):
        return matchup.prognose(self.t, self.p, {}, self.f)

    def test_gegner(self):
        self.f["BBB"]["pos"]["SG"] = 0.9
        niedrig = self.wert()
        self.f["BBB"]["pos"]["SG"] = 1.1
        hoch = self.wert()
        self.assertLess(niedrig["punkte"], hoch["punkte"])
        self.assertLess(niedrig["wert"], hoch["wert"])
        self.t["markt"] = "Unter"
        self.assertAlmostEqual(self.wert()["wert"] + hoch["wert"], 100)
        self.f["BBB"]["f"][0] = 1.1
        self.assertGreater(self.wert()["wuerfe"], hoch["wuerfe"])

    def test_dd_und_fehlende_daten(self):
        self.assertFalse(nba.doppelt(self.p["tage"][0][3:]))
        self.t["markt"] = "DD"
        self.assertEqual(self.wert()["anteil"], 0)
        self.f["BBB"]["f"][5] = 1.2
        self.assertEqual(self.wert()["anteil"], 100)
        self.f["BBB"]["pos"] = {}
        self.assertIsNone(self.wert()["faktor"])
        self.p["tage"][0] = self.p["tage"][0][:9]
        self.assertIsNone(self.wert())
