import unittest
from datetime import datetime
import gesamt


class GesamtTest(unittest.TestCase):
    def test_paar(self):
        def preis(name, linie):
            return dict(name=name, point=linie, price=1.9)
        markt = dict(key="totals", outcomes=[preis("Under",221),preis("Over",221),preis("Over",220)])
        event = dict(bookmakers=[dict(title="Test",markets=[markt])])
        self.assertEqual(gesamt.angebote(event),[dict(linie=221,kurse=[["Test",1.9,1.9]])])

    def test_vorher(self):
        daten = {}
        for tag in range(1,21):
            for team in range(10):
                for i in range(10):
                    daten[f"{team}-{i}",f"2026-12-{tag:02}"] = [
                        "Name",str(team),str(team^1),11,4,3,1,1,24,9,4,2,1,1,"",1,2,team%2==0]
        form=gesamt.teamform(daten)
        spiel=dict(teams=["0","1"],zeit="2026-12-21T02:00:00Z",linien=[dict(linie=220),dict(linie=220.5)])
        m=gesamt.prognose(form,spiel,{}, {})
        self.assertEqual(m["teams"][0]["n"],19)
        self.assertAlmostEqual(m["wert"],218)
        for l in spiel["linien"]:
            v=l["varianten"]
            self.assertEqual(set(v),{"team","form","markt"})
            self.assertAlmostEqual(v["markt"]["modell"],.75*l["linie"]+.25*v["team"]["modell"])
            for neu in v.values():
                self.assertLessEqual(sum(neu["chancen"]),100.00001)
                if l["linie"]==220.5:
                    self.assertAlmostEqual(sum(neu["chancen"]),100)
        vorher=spiel["linien"][0]["varianten"]
        form["0"][0]["angriff"]=300
        gesamt.prognose(form,spiel,{}, {})
        self.assertEqual(vorher,spiel["linien"][0]["varianten"])
        ganz,halb=spiel["linien"]
        self.assertLess(ganz["ueber"]+ganz["unter"],100)
        self.assertAlmostEqual(halb["ueber"]+halb["unter"],100)
        self.assertLess(gesamt.prognose(form,spiel,{"0-1":dict(name="A",team="0")},{"0-1":["aus"]})["wert"],m["wert"])
        self.assertIsNone(gesamt.prognose({},spiel,{},{}))
        spiel["modell"]=m
        gesamt.rechnen({"gesamt":{"a":spiel}},datetime.fromisoformat("2026-12-21T02:10:00Z"))
        self.assertIs(spiel["modell"],m)
