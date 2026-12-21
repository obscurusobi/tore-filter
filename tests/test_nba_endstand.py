import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import nba


class EndstandTest(unittest.TestCase):
    def setUp(self):
        self.start = datetime.fromisoformat("2026-12-21T02:10:00Z")
        self.jetzt = self.start + timedelta(hours=3)
        self.tipp = dict(zeit=self.start.isoformat(), teams=["BOS", "LAL"],
                         team="BOS", name="Max Test", markt="Über")
        self.h = {"tipps": [self.tipp, dict(self.tipp, markt="DD")]}
        self.status = {"type": {"name": "STATUS_FINAL"}}
        teams = [{"displayName": n} for n in ("Boston Celtics", "Los Angeles Lakers")]
        spiel = {"status": self.status, "competitors": [{"team": t} for t in teams]}
        self.event = dict(id="1", date=self.start.isoformat(), status=self.status, competitions=[spiel])
        self.person = dict(athlete=dict(displayName="Max Test"), stats=["32", "10", "20", "3", "1", "0"])
        gruppe = dict(labels=["MIN", "REB", "PTS", "BLK", "AST", "STL"], athletes=[self.person])
        self.box = dict(header=dict(competitions=[spiel]),
                        boxscore=dict(players=[dict(team=teams[0], statistics=[gruppe])]))

    def abruf(self, url):
        if url.endswith("scoreboard?dates=20261220"):
            return json.dumps(dict(events=[self.event]))
        return json.dumps(self.box)

    def test_endstand_einmal(self):
        with patch.object(nba, "abruf", side_effect=self.abruf) as laden:
            self.assertTrue(nba.ergebnisse_offen(self.h, self.jetzt))
            nba.spielerergebnisse(self.h, self.jetzt)
            self.assertEqual([t["wert"] for t in self.h["tipps"]], [20, 1])
            self.assertFalse(nba.ergebnisse_offen(self.h, self.jetzt))
            nba.spielerergebnisse(self.h, self.jetzt)
            self.assertEqual(laden.call_count, 2)

    def test_offen(self):
        with patch.object(nba, "abruf", side_effect=self.abruf) as laden:
            self.status["type"]["name"] = "STATUS_IN_PROGRESS"
            nba.spielerergebnisse(self.h, self.jetzt)
            self.assertEqual(laden.call_count, 1)
            self.status["type"]["name"] = "STATUS_FINAL"
            self.person["didNotPlay"] = True
            nba.spielerergebnisse(self.h, self.jetzt)
            self.assertTrue(all("wert" not in t for t in self.h["tipps"]))

    def test_fenster(self):
        self.assertFalse(nba.ergebnisse_offen(self.h, self.start))
        self.assertFalse(nba.ergebnisse_offen(self.h, self.start + timedelta(days=1)))
        self.assertTrue(nba.ergebnisse_offen({"strategien": {"a": self.tipp}}, self.jetzt))
