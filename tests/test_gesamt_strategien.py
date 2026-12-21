import json
import unittest
from datetime import datetime
from unittest.mock import patch

import gesamt
import nba


class StrategienTest(unittest.TestCase):
    def setUp(self):
        self.linie=dict(linie=225.5,kurse=[["DraftKings",1.94,1.89]],
                        varianten={"form":dict(modell=215.5,chancen=[30,70])})
        self.spiel=dict(teams=["BOS","LAL"],zeit="2026-12-22T01:00:00Z",
                        stand="2026-12-21T23:00:00Z",berechnet="2026-12-21T23:10:00Z",
                        modell={"wert":220},linien=[self.linie])

    def test_grenzen(self):
        t=gesamt.strategie_tipp
        self.assertEqual(t(self.spiel,"bericht")["namen"],["A","B"])
        self.assertEqual(t(self.spiel,None)["namen"],["B"])
        self.linie["kurse"][0][2]=1.90
        self.assertEqual(t(self.spiel,"bericht")["namen"],["B"])
        self.linie["varianten"]["form"]["modell"]=215.501
        self.assertIsNone(t(self.spiel,"bericht"))
        self.linie["kurse"][0][2]=1.85
        self.assertEqual(t(self.spiel,"bericht")["namen"],["A"])
        self.linie["varianten"]["form"]["chancen"]=[50,50]
        self.assertIsNone(t(self.spiel,"bericht"))

    def test_ergebnis(self):
        h=dict(gesamt={"id":self.spiel},einsatz=dict(stand=self.spiel["stand"],abdeckung=["BOS","LAL"]))
        gesamt.strategien(h,datetime.fromisoformat(self.spiel["berechnet"]),nba)
        self.linie["kurse"][0][2]=2.05
        t=h["strategien"]["id"]
        e=dict(date="2026-12-22T01:00:00Z",status=dict(type=dict(name="STATUS_IN_PROGRESS")),
               competitions=[dict(competitors=[dict(homeAway=k,score=p,team=dict(displayName=n))
               for k,p,n in [("away",96,"Lakers"),("home",101,"Celtics")]])])
        with patch.object(nba,"abruf",side_effect=lambda url:json.dumps({"events":[e]})):
            for status in ("STATUS_IN_PROGRESS","STATUS_FINAL"):
                e["status"]["type"]["name"]=status
                gesamt.strategien(h,datetime.fromisoformat("2026-12-22T04:30:00Z"),nba)
                if status=="STATUS_IN_PROGRESS":
                    self.assertNotIn("punkte",t)
        self.assertEqual(t["punkte"],[101,96])
        self.assertEqual(t["quote"],1.89)
