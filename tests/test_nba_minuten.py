from unittest import TestCase
from datetime import date
from nba_minuten import prognose


class Minuten(TestCase):
    def test_nur_fruehere_spiele(self):
        t = dict(id="1", team="A", markt="Über", linie=15.5, zeit="2026-12-11T00:00:00Z",
                 matchup=dict(minuten=25, punkte=15, wert=48, anteil=47))
        daten = {"A":[[f"2026-12-{i:02}",5,{"1":(30,1)}] for i in range(9,3,-1)]}
        alt = prognose(t,daten,{})
        self.assertEqual(alt["start"],100)
        self.assertGreater(alt["minuten"],25)
        daten["A"].insert(0,["2026-12-10",12,{"1":(2,0)}])
        archiv = {"1":{date(2026,12,10):("",99)}}
        self.assertEqual(alt,prognose(t,daten,archiv))
        archiv["1"][date(2026,12,9)] = ("",20)
        neu = prognose(t,daten,archiv)
        self.assertEqual(neu["n"],1)
        self.assertGreater(neu["streu"],alt["streu"])
        self.assertIsNone(prognose(t,{},{}))

    def test_verlauf_getrennt(self):
        t = dict(id="1", team="A", markt="Über", linie=15.5, zeit="2026-12-11T00:00:00Z",
                 matchup=dict(minuten=25, punkte=15, wert=48, anteil=47, gegner="B"))
        daten = {k:[[f"2026-12-{i:02}",i*2,{"1":(30,1,6,12,4,2,i*2)}] for i in range(9,3,-1)] for k in "AB"}
        neu = prognose(t,daten,{})
        self.assertEqual(neu["chancen"],prognose(t,{"A":daten["A"]},{})["chancen"])
        self.assertEqual(neu["verlauf"]["viertel"],[6,6])
        self.assertEqual(len(neu["verlauf"]["chancen"]),3)
