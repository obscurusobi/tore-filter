"""Keine Ergebnisse aus der Zukunft und dieselben Filter wie im Live-Betrieb."""
import unittest
from datetime import date, timedelta

import app
import backtest


def zeile(tag, a, b, x=1, y=1):
    return dict(saison="2023-24", liga="de", datum=(date(2023, 10, 1) + timedelta(days=tag)).isoformat(),
                heim=a, gast=b, tore_heim=x, tore_gast=y)


def auswerten(spiele):
    return backtest.berechnen(spiele, app.form, app.h2h, app.auswahl)[0]


class Ruecktest(unittest.TestCase):
    def setUp(self):
        self.spiele = [zeile(i, name, str(i), 2, 1) for i in range(5) for name in ("A", "B")]
        self.duell = zeile(6, "B", "A", 0, 3)

    def test_keine_zukunft_oder_gleicher_tag(self):
        daten = self.spiele + [self.duell, zeile(6, "A", "B"), zeile(8, "A", "B")]
        reihe = list(backtest.zeitreihe(daten[::-1], "2023-24"))
        for r, a, b, d in reihe:
            self.assertTrue(all(m["utcDate"] < r["datum"] for m in a+b+d))
        self.assertEqual(len(reihe[-1][3]), 2)
        self.assertEqual(len(reihe[-2][3]), 0)

    def test_auswahl_unabhaengig_vom_endstand(self):
        for tore in (0, 3):
            gruppe = auswerten(self.spiele + [self.duell, zeile(7, "A", "B", 0, tore)])
            self.assertEqual(gruppe["form"], 2)
            self.assertEqual(gruppe["duelle"], 1)
            for i in (0, 1):
                self.assertEqual(gruppe["werte"][i], [int(tore == 3), 1, int(tore == 3), 1])
            self.assertEqual(gruppe["werte"][2][3], 4)

    def test_vorlauf_und_duellgrenze(self):
        historie = [zeile(-400+i, "A", "B") for i in range(15)]
        for r in historie:
            r["saison"] = "2022-23"
        reihe = list(backtest.zeitreihe(historie + [zeile(0, "A", "B")], "2023-24"))
        self.assertEqual(len(reihe), 1)
        _, a, b, d = reihe[0]
        self.assertFalse(a or b)
        self.assertEqual(len(d), 10)

    def test_archiv(self):
        daten = backtest.laden()
        self.assertEqual(len(daten), 8897)
        self.assertEqual(len({(r["saison"], r["liga"], r["heim"], r["gast"]) for r in daten}), len(daten))
        self.assertTrue(all(int(r[k]) >= 0 for r in daten for k in ("tore_heim", "tore_gast")))
