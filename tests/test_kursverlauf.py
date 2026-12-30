import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import nba
import kursverlauf as k


class TestVerlauf(unittest.TestCase):
    def setUp(self):
        self.jetzt = datetime(2026, 12, 31, 20, tzinfo=timezone.utc)
        self.start = self.jetzt + timedelta(minutes=20)
        t = dict(spiel="abc", zeit=self.start.isoformat(), goldBasis=True,
                 markt="Über", stand=(self.jetzt-timedelta(hours=2)).isoformat())
        self.h = dict(tipps=[t, t.copy()], spieler={"1": dict(name="Test", team=nba.TEAMS["Hawks"])},
                      lauf=t["stand"], einsatz=dict(geprueft=t["stand"]), monat="2026-12", rest=21)
        angebot = dict(description="Test", price=1.9, point=20, name="Over")
        self.event = dict(id="abc", commence_time=t["zeit"], home_team="Hawks", away_team="Nuggets",
                          bookmakers=[dict(title="A", markets=[dict(outcomes=[angebot])])])

    def test_einmal_pro_spiel(self):
        with patch.object(nba, "api", return_value=self.event) as api:
            self.assertTrue(k.faellig(self.h, self.jetzt))
            for _ in range(2):
                k.speichern(self.h, nba, {}, lambda: self.jetzt)
            api.assert_called_once()
            self.assertFalse(k.faellig(self.h, self.jetzt))
            self.assertEqual(self.h["kursverlauf"]["abc"]["vorab"]["preise"]["1"]["Über"], [[20, {"A": 1.9}]])

    def test_puffer_und_verspaetung(self):
        with patch.object(nba, "api", return_value=self.event) as api:
            self.h["rest"] = 20
            k.speichern(self.h, nba, {}, lambda: self.jetzt)
            api.assert_not_called()
            self.h["rest"] = 21
            k.speichern(self.h, nba, {}, iter([self.jetzt, self.jetzt, self.start]).__next__)
            api.assert_called_once()
            self.assertNotIn("kursverlauf", self.h)

    def test_ausfall(self):
        self.h["rest"] = 30
        with patch.object(nba, "api", return_value=self.event) as api:
            for gold in ({}, {"abc": {"1": ["2"]}}):
                self.h["gold"] = gold
                k.speichern(self.h, nba, {}, lambda: self.jetzt-timedelta(minutes=40))
            api.assert_called_once()
            self.assertIn("ausfall", self.h["kursverlauf"]["abc"])
            self.assertTrue(k.faellig(self.h, self.jetzt))
