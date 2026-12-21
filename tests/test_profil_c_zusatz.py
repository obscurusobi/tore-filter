"""Festes Zusatzarchiv, getrennt von den laufenden NBA-Prognosen."""
import json
import unittest
from datetime import datetime
from pathlib import Path


class ProfilCZusatzTest(unittest.TestCase):
    def test_quelle_und_regeln(self):
        datei = Path(__file__).parents[1] / "data" / "profil-c-zusatz.json"
        daten = json.loads(datei.read_text(encoding="utf8"))
        spiele = set(map(tuple, daten["spiele"]))
        self.assertEqual(len(spiele), 44)
        auswahl = set()
        netto = 0
        treffer = 0
        for t in daten["tipps"]:
            start = datetime.fromisoformat(t["start"])
            stand = datetime.fromisoformat(t["stand"])
            self.assertLessEqual(datetime.fromisoformat(t["bericht"]), stand)
            self.assertLess(stand, start)
            self.assertEqual(t["tag"], str(start.date()))
            self.assertIn((t["tag"], t["spiel"]), spiele)
            key = t["tag"], t["name"]
            self.assertNotIn(key, auswahl)
            auswahl.add(key)
            self.assertGreaterEqual(t["minuten"], 30)
            self.assertGreaterEqual(t["form"], 4)
            self.assertTrue(1 < t["quote"] < 2)
            self.assertGreaterEqual(round(t["prognose"]-100/t["quote"], 1), 10)
            self.assertIn(t["markt"], ("Über", "Unter"))
            hit = (t["wert"] > t["linie"]) == (t["markt"] == "Über")
            treffer += hit
            netto += round(t["quote"]*100)*hit-100
        self.assertEqual((len(auswahl), treffer, netto), (13, 9, 394))
