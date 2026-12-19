"""Prüfung der Simulation mit fiktiven Quoten und Ergebnissen."""
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal
from unittest import TestCase

import app
import kombis
import quotentest
from test_parallel_kombis import spiel


class Quotenvergleich(TestCase):
    def test_grenzen(self):
        for wert, band in [("1.29", None), ("1.30", "1.30"), ("1.49", "1.30"),
                           ("1.50", "1.50"), ("1.70", "1.70"), ("1.90", "1.90"),
                           ("2.09", "1.90"), ("2.10", "2.10"), ("2.49", "2.10"),
                           ("2.50", "2.50"), ("8.00", "2.50")]:
            self.assertEqual(quotentest.bereich(wert), band)

    def test_auswahl_unabhaengig_und_eingefroren(self):
        tag = datetime.now(app.BERLIN).replace(hour=14) + timedelta(days=2)
        spiele = [spiel(i) for i in range(7)]
        for s, q in zip(spiele, (1.1, 1.2, 1.4, 1.6, 1.75, 2, 2.4)):
            s.update(anstoss=tag, quote=q, kandidat25=False)
        h = {"spiele": {}}
        app.merken(h, spiele)
        kombis.bilden(h, spiele)
        archiv = h["quotentest"][tag.date().isoformat()]
        self.assertEqual(set(archiv), set(quotentest.BEREICHE))
        self.assertEqual(len(h["kombis"]), 2)
        original = deepcopy(archiv)
        spiele[1]["quote"] = 1.9
        kombis.bilden(h, spiele[::-1])
        self.assertEqual(h["quotentest"][tag.date().isoformat()], original)
        self.assertEqual(quotentest.bilanz(h, "1.30")["offen"], 1)

    def test_rueckgang_und_serie(self):
        h = {"spiele": {}, "quotentest": {}}
        for i, erg in reversed(list(enumerate([0, 3, 0, 0, 3, None, 0]))):
            key = str(i)
            h["spiele"][key] = {"ergebnis": None if erg is None else [erg, 0], "ausgefallen": i == 6}
            h["quotentest"][key] = {"1.90": {"quote": "2.00", "tipps": [{"id": key, "grenze": 2}]}}
        self.assertEqual(quotentest.bilanz(h, "1.90"), dict(
            n=5, treffer=2, offen=1, saldo=-5, serie=2, rueckgang=10, roi=Decimal("-0.2")))
        self.assertIn("-20,0%", quotentest.ansicht(h))
        self.assertIsNone(quotentest.bilanz(h, "2.50")["roi"])
