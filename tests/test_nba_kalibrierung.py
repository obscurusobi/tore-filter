import unittest
from datetime import datetime
import nba_kalibrierung as k


def linien(tag, spiel="a"):
    return [dict(zeit=f"2026-12-{tag:02}T20:00:00Z", stand=f"2026-12-{tag:02}T18:00:00Z",
                 teams=["BOS", "MIA"], spiel=spiel, id="7", linie=15.5, markt=seite, kurse={"A": 2},
                 serie=[1]*16+[0]*4, statistisch=True, wert=20,
                 modell=dict(wert=90, minutenwert=70, ohne=1, vorher={"wert": 72}),
                 matchup=dict(wert=86, auffaellig=seite=="Über"))
            for seite in ("Über", "Unter")]


class KalibrierungTest(unittest.TestCase):
    def test_start_und_gewicht(self):
        a = linien(1)
        k.berechnen(a, [])
        p = a[0]["nachgerechnet"]
        self.assertEqual(p["markt"], 50)
        self.assertEqual(p["gewicht"], 50)
        self.assertEqual(p["wert"], 62.8)
        self.assertTrue(p["auffaellig"])

    def test_kein_blick_in_die_zukunft(self):
        a, b, c = linien(1), linien(2), linien(3)
        k.berechnen(c+b+a, [])
        self.assertEqual(b[0]["nachgerechnet"]["n"], 0)
        self.assertEqual(c[0]["nachgerechnet"]["n"], 1)
        vorher = c[0]["nachgerechnet"].copy()
        c[0]["wert"] = b[0]["wert"] = 0
        k.berechnen(a+b+c, [])
        self.assertEqual(c[0]["nachgerechnet"], vorher)
        a[0]["wert"] = 0
        k.berechnen(a+b+c, [])
        self.assertLess(c[0]["nachgerechnet"]["wert"], vorher["wert"])

    def test_nur_identischer_markt(self):
        for feld, wert in [("kurse", {"B": 2}), ("linie", 16.5), ("id", "8"),
                           ("stand", "2026-12-01T18:01:00Z"), ("erfasst", {"A": "spaeter"})]:
            a = linien(1)
            a[1][feld] = wert
            k.berechnen(a, [])
            self.assertNotIn("nachgerechnet", a[0])

    def test_vorab_bleibt_getrennt(self):
        a = linien(3)
        k.berechnen([], a, datetime.fromisoformat("2026-12-03T19:00:00Z"))
        vorher = a[0]["kalibriert"].copy()
        k.berechnen(linien(1), a, datetime.fromisoformat("2026-12-03T20:00:00Z"))
        k.berechnen(linien(1), a)
        self.assertEqual(a[0]["kalibriert"], vorher)
        self.assertNotEqual(a[0]["nachgerechnet"], vorher)

    def test_kein_doppeltes_training(self):
        a = linien(3)
        k.berechnen(linien(1), linien(1, "andere_ID")+a)
        self.assertEqual(a[0]["nachgerechnet"]["n"], 1)

    def test_double_double(self):
        t = dict(linien(1)[0], markt="DD", linie=None, wert=1)
        k.berechnen([t], [])
        self.assertNotIn("nachgerechnet", t)
        t["nein"] = {"A": 3}
        k.berechnen([t], [])
        self.assertEqual(t["nachgerechnet"]["markt"], 60)
        self.assertTrue(k.treffer(t))
