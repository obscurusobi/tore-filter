import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path


class GoldArchivTest(unittest.TestCase):
    def test_zeitpunkte_und_eindeutigkeit(self):
        a = json.loads((Path(__file__).resolve().parents[1] / "data/gold-archiv.json").read_bytes())
        tipps = a["tipps"]
        self.assertEqual(len(tipps), 1337)
        self.assertEqual(len({t["spiel"][:10] for t in tipps}), 120)
        self.assertEqual(len({(t["spiel"], t["id"]) for t in tipps}), len(tipps))
        for t in tipps:
            self.assertLessEqual(datetime.fromisoformat(t["bericht"]) + timedelta(minutes=15),
                                 datetime.fromisoformat(t["zeit"]))
            self.assertEqual(t["markt"], "Über")
            self.assertEqual(len(t["serie"]), 20)
            self.assertTrue(t["vergleich"])
            for v in t["vergleich"]:
                self.assertGreaterEqual(min(v["mit"], v["ohne"]), 3)
                self.assertGreaterEqual(min(v["minuten"], v["punkte"]), 2)
        stark = [t for t in tipps if any(min(v["minuten"], v["punkte"]) >= 5 for v in t["vergleich"])]
        self.assertEqual(len(stark), 445)
        self.assertEqual(sum(t["wert"] > t["linie"] for t in stark), 225)
