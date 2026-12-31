import unittest
from datetime import datetime, timedelta, timezone
from nba_value import sichern


class ValueTest(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2027,1,1,tzinfo=timezone.utc)
        self.b="Tipico DE"
        self.h=dict(tipps=[],einsatz=dict(stand=self.now.isoformat()))
        for markt,q,p in [("Über",2,55),("Unter",1.8,45)]:
            self.h["tipps"].append(dict(id="1",spiel="s",team="A",teams=["A","B"],name="Test",
                zeit=(self.now+timedelta(hours=1)).isoformat(),linie=13.5,markt=markt,
                matchup=dict(wert=p),kurse={self.b:q},pulse={self.b:[[self.now.isoformat(),q]]}))

    def test_verlauf(self):
        sichern(self.h,self.now)
        a=self.h["valueArchiv"]["s|1"]
        self.assertAlmostEqual(a["marktwert"],100*1.8/3.8)
        self.assertEqual(a["ev"],10)
        self.assertNotIn("letzteQuote",a)
        t=self.h["tipps"][0]
        for minute,preis in [(10,2),(20,1.7),(61,1.5)]:
            nun=self.now+timedelta(minutes=minute)
            t["pulseZeit"]={self.b:nun.isoformat()}
            t["kurse"][self.b]=preis
            t["pulse"][self.b].append([nun.isoformat(),preis])
            sichern(self.h,nun)
            self.assertEqual(a["letzteQuote"],2 if minute==10 else 1.7)
            self.assertEqual(a["quote"],2)

    def test_linie(self):
        sichern(self.h,self.now)
        nun=self.now+timedelta(minutes=30)
        for t in self.h["tipps"]:
            t["linie"]=14.5
            t["pulseZeit"]={self.b:nun.isoformat()}
        sichern(self.h,nun)
        self.assertNotIn("letzteQuote",self.h["valueArchiv"]["s|1"])
        self.assertEqual(self.h["valueArchiv"]["s|1"]["linie"],13.5)

    def test_ohne_gegenquote(self):
        self.h["tipps"].pop()
        sichern(self.h,self.now)
        self.assertFalse(self.h["valueLive"])
