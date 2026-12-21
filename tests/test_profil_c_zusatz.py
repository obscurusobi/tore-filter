"""Festes Zusatzarchiv, getrennt von den laufenden NBA-Prognosen."""
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path


class ProfilCZusatzTest(unittest.TestCase):
    def test_quelle_und_regeln(self):
        self.pruefen("profil-c-zusatz.json", 44, (13, 9, 394))

    def test_vorsaison(self):
        self.pruefen("profil-c-2526.json", 35, (13, 6, -183))

    def test_archiv(self):
        self.pruefen("profil-c-archiv.json", 859, (215, 112, -656), False)

    def pruefen(self, name, anzahl, bilanz, zeitstempel=True):
        datei = Path(__file__).parents[1] / "data" / name
        daten = json.loads(datei.read_text(encoding="utf8"))
        spiele = set(map(tuple, daten["spiele"]))
        self.assertEqual(len(spiele), anzahl)
        if not zeitstempel:
            alt = json.loads(datei.with_name("profil-c-2526.json").read_text(encoding="utf8"))
            self.assertTrue(spiele.isdisjoint(map(tuple, alt["spiele"])))
        auswahl = set()
        netto = 0
        treffer = 0
        for t in daten["tipps"]:
            start = datetime.fromisoformat(t["start"])
            bericht = datetime.fromisoformat(t["bericht"])
            if zeitstempel:
                self.assertLessEqual(bericht, datetime.fromisoformat(t["stand"]))
                self.assertLess(datetime.fromisoformat(t["stand"]), start)
            else:
                self.assertNotIn("stand", t)
                self.assertGreaterEqual((start-bericht).total_seconds(), 900)
            self.assertEqual(t["tag"], str(start.date()))
            self.assertIn((t["tag"], t["spiel"]), spiele)
            key = t["tag"], t["name"]
            self.assertNotIn(key, auswahl)
            auswahl.add(key)
            self.assertGreaterEqual(t["minuten"], 30)
            self.assertGreaterEqual(t["form"], 4)
            self.assertTrue(1 < t["quote"] < 2)
            # Das Modell rundet Abstand und angezeigte Prognose getrennt.
            abstand = t["prognose"] - 100 / t["quote"]
            self.assertGreaterEqual(t.get("abstand", round(abstand, 1)), 10)
            self.assertLessEqual(abs(t.get("abstand", abstand) - abstand), 0.100001)
            self.assertIn(t["markt"], ("Über", "Unter"))
            hit = (t["wert"] > t["linie"]) == (t["markt"] == "Über")
            treffer += hit
            netto += round(t["quote"]*100)*hit-100
        self.assertEqual((len(auswahl), treffer, netto), bilanz)

    def test_zeitliche_kontrolle(self):
        datei = Path(__file__).parents[1] / "data/profil-c-archiv.json"
        daten = json.loads(datei.read_text(encoding="utf8"))
        bilanz = [[0, 0, 0], [0, 0, 0]]
        for t in daten["tipps"]:
            grenze = (datetime.fromisoformat(t["tag"])-timedelta(days=1)).date()
            z, h = .5, 1
            # Pro Tag Anzahl, Summe x*y und Summe x² wie in nba_kalibrierung.
            for tag, (_, xy, xx) in sorted(daten["training"].items()):
                if tag < str(grenze):
                    z += xy
                    h += xx
            m = t["gegenquote"]/(t["gegenquote"]+t["quote"])
            wert = m + min(.75, max(0, z/h))*(t["rohwert"]-m)
            self.assertEqual(round(round(100*wert, 10), 1), t["kalibriertTest"])
            self.assertLess(round(t["kalibriertTest"]-100/t["quote"], 1), 10)
            ueber = t["markt"] == "Über"
            if (t["form"] == 5 if ueber else 1.8 <= t["quote"] < 1.9):
                b = bilanz[int(t["tag"] >= "2026-02-01")]
                hit = (t["wert"] > t["linie"]) == ueber
                b[0] += 1
                b[1] += hit
                b[2] += round(t["quote"]*100)*hit-100
        self.assertEqual(bilanz, [[61, 37, 759], [48, 28, 368]])
