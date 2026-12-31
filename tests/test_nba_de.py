import unittest
import nba_de


class TestDE(unittest.TestCase):
    def test_spieler(self):
        p = dict(active=True,playerName="Ware, Kel'el",price=1.85)
        m = dict(marketActive=True,outcomes={"1":{"players":{"4":p}}})
        b = dict(markets={"5":m})
        daten = dict(bookmakerOdds={"tipico":b,"winamax.de":b,"winamax.fr":b})
        ms = {"5":["player_points",16.5,{"1":"Over"}]}
        a = nba_de.angebote(daten,ms)
        self.assertEqual([x["title"] for x in a],["Tipico DE","Winamax DE"])
        self.assertEqual(a[0]["markets"][0]["outcomes"][0],dict(name="Over",point=16.5,description="Kel'el Ware",price=1.85))
        p["active"]=False
        self.assertFalse(nba_de.angebote(daten,ms))

    def test_ausland(self):
        event=dict(bookmakers=[dict(key=k) for k in ["winamax_fr","tipico_de","draftkings"]])
        self.assertEqual(nba_de.deutsch(event)["bookmakers"],[dict(key="tipico_de",title="Tipico DE")])

    def test_zuordnung(self):
        s=dict(home_team="Atlanta Hawks",away_team="Milwaukee Bucks",commence_time="2027-01-01T01:10:00Z")
        f=dict(participant1Name="Atlanta Hawks",participant2Name="Milwaukee Bucks",fixtureId="a",statusId=0,startTime="2027-01-01T01:00:00Z")
        self.assertEqual(nba_de.zuordnen(s,[f]),f)
        self.assertIsNone(nba_de.zuordnen(s,[f,f]))
