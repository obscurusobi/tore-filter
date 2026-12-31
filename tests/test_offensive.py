import json
import unittest
from pathlib import Path
import offensive


class TestOffensive(unittest.TestCase):
    def test_gleiche_szenarien(self):
        rows = [[0,0,0,17,0,0,0,0,30,12,4,3,0,0,0,2,3]]*20
        p = {"rotation":{"offensive":dict(wuerfe=13,drei=4,frei=3,punkte=18)}}
        t = dict(spiel="abc",id="1",markt="Über",linie=16.5,modell=dict(wert=55),matchup=dict(minuten=31))
        a = offensive.prognose(t,p,rows)
        t.update(markt="Unter",wert=99)
        b = offensive.prognose(t,p,rows)
        self.assertEqual(a["mindestwurf"],11)
        self.assertGreaterEqual(a["sicherheit"],a["voll"])
        self.assertEqual(a["sicherheit"],b["sicherheit"])
        self.assertAlmostEqual(a["kombiniert"]+b["kombiniert"],106,delta=.1)
        self.assertAlmostEqual(a["simulation"]+b["simulation"],100)
        self.assertAlmostEqual(a["mittel"],18,delta=.3)
        self.assertEqual(a["band"],b["band"])
        self.assertIsNone(offensive.prognose(t,p,rows[:5]))
        self.assertIsNone(offensive.prognose(t,{},rows))

    def test_archiv(self):
        daten = Path(__file__).resolve().parents[1]/"data"
        neu = json.loads((daten/"offensive-test.json").read_bytes())
        self.assertEqual(neu.keys(),json.loads((daten/"rotation-test.json").read_bytes()).keys())
        self.assertTrue(all(len(p)==2 and all(0<=x<=100 for x in p) for p in neu.values()))
        netto = [0,0]
        for t in json.loads((daten/"gold-archiv.json").read_bytes())["tipps"]:
            for i,p in enumerate(neu.get(t["spiel"]+"|"+t["id"],[])):
                q = max(t["kurse"].values())
                if p>=100/q+5:
                    netto[i] += round(500*q)-500 if t["wert"]>t["linie"] else -500
        self.assertEqual(netto,[13040,12800])
