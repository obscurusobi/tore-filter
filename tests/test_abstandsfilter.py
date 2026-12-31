from datetime import datetime, timezone
import unittest
from nba import abstandsfilter_sichern

class TestAbstand(unittest.TestCase):
    def test_auswahl(self):
        def t(l,q,markt="Über",p=15.5):
            return dict(zeit="2027-01-02T00:00:00Z", markt=markt, spiel="s",id="p",
                        linie=l, kurse={"DE":q}, matchup=dict(punkte=p, defense=115, liga=114))
        a,b,c,d,e,f=[t(14.5,1.8),t(15.5,1.85),t(13.5,1.86),t(12.5,1.7,"Unter",11.21),
                     t(15.5,2.2,"Unter",14),t(13.5,1.85)]
        f["matchup"]["defense"]=114
        tipps=[a,b,c,d,e,f]
        def update(day=1):
            return abstandsfilter_sichern(tipps,datetime(2027,1,day,tzinfo=timezone.utc))
        self.assertTrue(update())
        self.assertFalse(update())
        self.assertEqual([x.get("abstandsfilter") for x in tipps],[["A","B"],None,None,["C"],None,None])
        a["kurse"]["DE"]=1.79
        self.assertTrue(update())
        self.assertEqual(b["abstandsfilter"],["B"])
        b["wert"]=16
        self.assertFalse(update(2))
        self.assertEqual(b["abstandsfilter"],["B"])
