import unittest
from nba_duell import Profil


class StilTest(unittest.TestCase):
    def test_ausfall_und_zeitgrenze(self):
        team = {i:[0]*5+[[40]+[0]*5+[20]+[0]*5] for i in "abcd"}
        basis = {"01":[["A","B",team]]}
        rows = [[i,k,"G",sek,10,made,0] for i in "bcd" for k,sek,made in [("1",80,2),("2",30,6)]]
        profil = Profil(basis,{"01":{"B":rows},"02":{"B":rows*5}},"02")
        t = dict(id="a", markt="Über", linie=15.5,
                 matchup=dict(gegner="B",punkte=16,wert=55,anteil=53,wuerfe=12))
        a = profil.stil(t)
        self.assertEqual((a["wurf"],a["haupt"]),(60,"1"))
        b = profil.stil(t,{"1"})
        self.assertEqual(b["haupt"],"2")
        self.assertGreater(b["effekt"],0)
        self.assertIsNone(profil.stil(t,{"1","2"}))
