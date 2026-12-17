"""Prüfung der zeitlichen Trennung und des Abgleichs mit dem bisherigen Rücktest."""
import unittest
from collections import defaultdict

import app
import backtest
import optimierung as opt


class Optimierung(unittest.TestCase):
    def test_auswahl_ohne_pruefdaten(self):
        werte = defaultdict(lambda: [0, 0])
        for jahr in opt.TRAINING:
            werte[0, 0, jahr] = [70, 100]
            werte[0, 1, jahr] = [49, 49]  # zu geringe Abdeckung
            werte[0, 2, jahr] = [85, 100]
            werte[0, 3, jahr] = [100, 100]
        werte[0, 3, opt.TRAINING[-1]] = [50, 100]
        for jahr in opt.PRUEFUNG:
            werte[0, 0, jahr] = [100, 100]
            werte[0, 2, jahr] = [0, 100]
        self.assertEqual(opt.waehlen(werte, 0, app.wilson), 2)
        self.assertIsNone(opt.waehlen(werte, 1, app.wilson))

    def test_kontrollarchiv(self):
        daten = opt.kontrolldaten()
        self.assertEqual(len(daten), 250)
        self.assertEqual({r["saison"] for r in daten}, {"2026-27"})
        self.assertEqual(max(r["datum"] for r in daten), "2026-09-20")
        self.assertEqual(len({(r["liga"], r["heim"], r["gast"]) for r in daten}), len(daten))

    def test_originale_und_kontrolle(self):
        daten = backtest.laden()
        training, wahl = opt.lernen(daten, app.form, app.h2h, app.wilson)
        self.assertEqual(wahl, [0, 6, 3, 7, 4, 5, 5])
        self.assertTrue(all(jahr in opt.TRAINING for _, _, jahr in training))
        pruefung = opt.pruefen(daten + opt.kontrolldaten(), app.form, app.h2h, wahl)
        gruppen = backtest.berechnen(daten, app.form, app.h2h, app.auswahl)
        for jahr in opt.TRAINING + opt.PRUEFUNG[:1]:
            werte = training if jahr in opt.TRAINING else pruefung
            for i in range(len(opt.REGELN)):
                basis = [sum(g["werte"][i][j] for g in gruppen if g["saison"] == jahr.replace("-", "/"))
                         for j in (0, 1)]
                self.assertEqual(werte[i, 0, jahr], basis)
        self.assertEqual(pruefung[2, wahl[2], "2026-27"], [6, 7])
        self.assertEqual(pruefung[6, wahl[6], "2026-27"], [0, 6])
