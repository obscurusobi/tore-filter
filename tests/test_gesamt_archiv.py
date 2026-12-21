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

    def test_januar_kontrolle(self):
        def spiele(name):
            daten=json.loads(Path(f"data/gesamt-{name}.json").read_text(encoding="utf8"))
            return [s for tag in daten.values() for s in tag["spiele"]]
        bekannt={s["id"] for name in ("test","neu","vorjahr") for s in spiele(name)}
        januar=spiele("januar")
        self.assertEqual(len(januar),233)
        self.assertEqual(len({s["id"] for s in januar}-bekannt),233)
        bilanz=[]
        for s in januar:
            m=s["varianten"]["form"]
            for i,richtung in enumerate((1,-1)):
                if richtung*(m["modell"]-s["linie"])<5:
                    continue
                if m["chancen"][i]*s["quoten"][i]<=sum(m["chancen"]):
                    continue
                diff=richtung*(sum(s["punkte"])-s["linie"])
                bilanz.append(0 if not diff else round(100*s["quoten"][i])-100 if diff>0 else -100)
        self.assertEqual((len(bilanz),sum(bilanz)),(88,-60))
