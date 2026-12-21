from pathlib import Path
import json
from datetime import datetime
import unittest


class ArchivTest(unittest.TestCase):
    def test_gesamtpunkte(self):
        archiv=json.loads(Path("data/gesamt-test.json").read_text(encoding="utf8"))
        ids=set()
        saldo=tipps=treffer=0
        for tag in archiv.values():
            for s in tag["spiele"]:
                self.assertNotIn(s["id"],ids)
                ids.add(s["id"])
                self.assertLess(datetime.fromisoformat(tag["stand"]),datetime.fromisoformat(s["zeit"]))
                self.assertAlmostEqual(sum(s["chancen"]),100,places=3)
                for i,(chance,quote) in enumerate(zip(s["chancen"],s["quoten"])):
                    if chance>100/quote:
                        tipps+=1
                        gewonnen=(sum(s["punkte"])>s["linie"]) == (i==0)
                        treffer+=gewonnen
                        saldo+=round(quote*100)*gewonnen-100
        self.assertEqual((len(ids),tipps,treffer,saldo),(268,220,102,-2603))
